import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { fetchHourlyProfile, fetchMeteringDashboardSummary } from '../../lib/api/metering'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatKwh, formatPercentFigure } from '../../lib/numbers'
import { dashboardKwhFigure, fromZevRate, kwhTick } from '../../lib/dashboardFormatting'
import { useAuth } from '../../lib/auth'
import { useManagedZev } from '../../lib/managedZev'
import { useEnergyDataEligibility } from '../../lib/supplementary'
import { ChoiceFilter } from '../../components/ChoiceFilter'
import { PageSkeleton } from '../../components/PageSkeleton'
import { Notice } from '../../components/Notice'
import { StatCard } from '../../components/StatCard'
import { DashboardViews } from './DashboardViews'
import { MAX_DAYS } from '../analysis/consumption'
import { daysInPeriod } from '../../lib/dates'
import { OwnSystemNote } from '../../components/dashboard/OwnSystemNote'
import { BalanceChart } from '../../components/dashboard/BalanceChart'
import { EnergyFlowCard } from '../../components/dashboard/EnergyFlowCard'
import { HourlyProfileSection } from '../../components/dashboard/HourlyProfileSection'
import { ParticipantTableCard } from '../../components/dashboard/ParticipantTableCard'
import { type DashboardBodyProps, type DashboardBucket, useBucketLabelFormatters, useHourlyProfileRows } from './dashboardShared'
import { ResolutionSelect } from './ResolutionSelect'

export function ManagementDashboardBody(props: DashboardBodyProps) {
    const { period, periodReady, tab = 'balance' } = props
    const { t } = useTranslation()
    const { user } = useAuth()
    const { selectedZevId, selectedZev } = useManagedZev()
    const energyData = useEnergyDataEligibility()

    const [bucket, setBucket] = useState<DashboardBucket>('day')
    const [participantSelection, setParticipantSelection] = useState({ scopeId: selectedZevId, id: '', name: '' })
    if (participantSelection.scopeId !== selectedZevId) {
        setParticipantSelection({ scopeId: selectedZevId, id: '', name: '' })
    }
    // Derive before queries run, so a community switch cannot request the old participant.
    const selectedParticipantId = participantSelection.scopeId === selectedZevId ? participantSelection.id : ''
    const { formatBucketLabel, formatBucketTooltipLabel } = useBucketLabelFormatters(bucket)

    const summaryQuery = useQuery({
        queryKey: queryKeys.metering.dashboardSummary({
            role: user?.role,
            zevId: selectedZevId,
            participantId: selectedParticipantId,
            from: period.from,
            to: period.to,
            bucket,
        }),
        queryFn: () =>
            fetchMeteringDashboardSummary({
                dateFrom: period.from,
                dateTo: period.to,
                bucket,
                zevId: selectedZevId,
                participantId: selectedParticipantId || undefined,
            }),
        enabled: periodReady && !!selectedZevId && (
            tab === 'balance' || (tab === 'analysis' && daysInPeriod(period.from, period.to) <= MAX_DAYS)
        ),
    })
    const hourlyProfileQuery = useQuery({
        queryKey: queryKeys.metering.hourlyProfile(period.from, period.to, selectedZevId || undefined, selectedParticipantId || undefined),
        queryFn: () =>
            fetchHourlyProfile({
                dateFrom: period.from,
                dateTo: period.to,
                zevId: selectedZevId,
                participantId: selectedParticipantId || undefined,
            }),
        enabled: periodReady && tab === 'balance' && !!selectedParticipantId,
    })

    const summary = summaryQuery.data
    // A manager is usually a participant too: their own rows in this community, marked in the table.
    const ownParticipantIds = useMemo(
        () =>
            (user?.memberships ?? [])
                .find((membership) => membership.zev === selectedZevId)
                ?.participants.filter((participant) => participant.live)
                .map((participant) => participant.id) ?? [],
        [user?.memberships, selectedZevId],
    )
    // The manager's own block belongs to "everyone" and to themselves, not to a view of somebody else.
    const showOwnBlock = !selectedParticipantId || ownParticipantIds.includes(selectedParticipantId)
    const wantsOwnEnergyData = energyData.historyEligible.some((point) => point.zev === selectedZevId && point.source === null)
    const highlightParticipantIds = useMemo(
        () => selectedParticipantId ? [selectedParticipantId] : undefined,
        [selectedParticipantId],
    )
    const selectedZevName = selectedZev?.name
    // Keep the choices stable while a different date or participant loads in this community.
    const rows = summary?.summary_kind === 'zev' ? summary.participant_stats : undefined
    const [lastOptions, setLastOptions] = useState({ zev: selectedZevId, rows })
    if (selectedZevId !== lastOptions.zev || (rows && rows !== lastOptions.rows)) {
        setLastOptions({ zev: selectedZevId, rows })
    }
    const participantStats = rows ?? (summaryQuery.isLoading && lastOptions.zev === selectedZevId ? lastOptions.rows : undefined) ?? []
    const selectedParticipantName = selectedParticipantId
        ? (summary?.summary_kind === 'zev' ? summary.selected_participant_name : null) || participantSelection.name || selectedParticipantId
        : undefined
    const participantOptions = participantStats.map(row => ({
        value: row.participant_id,
        label: row.participant_name || row.participant_id,
    }))
    if (selectedParticipantId && !participantOptions.some(option => option.value === selectedParticipantId)) {
        participantOptions.unshift({ value: selectedParticipantId, label: selectedParticipantName || selectedParticipantId })
    }
    for (const option of participantOptions) {
        if (ownParticipantIds.includes(option.value)) option.label += ` (${t('pages.dashboard.youBadge')})`
    }
    participantOptions.unshift({ value: '', label: t('pages.dashboard.allParticipants') })
    const setSelectedParticipantId = (id: string) => setParticipantSelection({
        scopeId: selectedZevId,
        id,
        name: participantStats.find((participant) => participant.participant_id === id)?.participant_name || id,
    })
    // Behind-meter generation makes the selected participant's from-ZEV rate misleading (spec §7.2).
    const selectedParticipantHasGeneration =
        summary?.summary_kind === 'zev' &&
        !!selectedParticipantId &&
        summary.participant_stats.some(
            (participant) => participant.participant_id === selectedParticipantId && participant.has_behind_meter_generation,
        )
    const ownerChartData = useMemo(() => {
        if (summary?.summary_kind !== 'zev') return []
        return summary.timeline.map((entry) => {
            const locally_consumed = Math.max(0, entry.consumed_kwh - entry.imported_kwh)
            const locally_produced = Math.max(0, entry.produced_kwh - entry.exported_kwh)
            const self_consumption_rate =
                entry.produced_kwh > 0 ? Math.round((locally_produced / entry.produced_kwh) * 1000) / 10 : null
            const from_zev_rate = selectedParticipantHasGeneration ? null : fromZevRate(locally_consumed, entry.consumed_kwh)
            return { ...entry, locally_consumed, locally_produced, self_consumption_rate, from_zev_rate }
        })
    }, [summary, selectedParticipantHasGeneration])
    const hourlyProfileData = useHourlyProfileRows(hourlyProfileQuery.data?.hourly_profile)
    const ownerSelfConsumption = useMemo(() => {
        if (summary?.summary_kind !== 'zev') return null
        const { produced_kwh, exported_kwh } = summary.zev_totals
        if (produced_kwh <= 0) return null
        const localKwh = Math.max(0, produced_kwh - exported_kwh)
        return { pct: (localKwh / produced_kwh) * 100, localKwh, producedKwh: produced_kwh }
    }, [summary])

    return (
        <DashboardViews
            {...props}
            participantId={selectedParticipantId}
            participantFilter={participantOptions.length === 1 ? null : participantOptions.length === 2 ? (
                <div className="dashboard-filter">
                    <ChoiceFilter showLabel
                        label={t('pages.dashboard.participant')} value={selectedParticipantId}
                        options={participantOptions} onChange={setSelectedParticipantId}
                    />
                </div>
            ) : (
                <label>
                    <span>{t('pages.dashboard.participant')}</span>
                    <select value={selectedParticipantId} onChange={(e) => setSelectedParticipantId(e.target.value)}>
                        {participantOptions.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
                    </select>
                </label>
            )}
            resolution={<ResolutionSelect value={bucket} onChange={setBucket} />}
        >
            {summaryQuery.isLoading && <PageSkeleton variant="kpiRow" />}
            {summaryQuery.isError && (
                <Notice tone="error" onRetry={() => void summaryQuery.refetch()} isRetrying={summaryQuery.isFetching}>
                    {t('pages.dashboard.failedAnalytics')}
                </Notice>
            )}
            {summary && summary.summary_kind === 'zev' && (
                <>
                    {/* ZEV-wide KPIs; the participant filter does not apply (spec §5.1). */}
                    <section className="kpi-row">
                        <StatCard
                            accent
                            label={t('pages.dashboard.stats.selfConsumptionRate')}
                            value={ownerSelfConsumption ? formatPercentFigure(ownerSelfConsumption.pct) : null}
                            unit="%"
                            hint={
                                ownerSelfConsumption
                                    ? t('pages.dashboard.hints.selfConsumption', {
                                          local: formatKwh(ownerSelfConsumption.localKwh, { maxDecimals: 0 }),
                                          total: formatKwh(ownerSelfConsumption.producedKwh, { maxDecimals: 0 }),
                                      })
                                    : undefined
                            }
                        />
                        <StatCard label={t('pages.dashboard.stats.producedInZev')} value={dashboardKwhFigure(summary.zev_totals.produced_kwh)} unit="kWh" />
                        <StatCard label={t('pages.dashboard.stats.consumedInZev')} value={dashboardKwhFigure(summary.zev_totals.consumed_kwh)} unit="kWh" />
                        <StatCard label={t('pages.dashboard.stats.importedFromGrid')} value={dashboardKwhFigure(summary.zev_totals.imported_kwh)} unit="kWh" />
                        <StatCard label={t('pages.dashboard.stats.exportedToGrid')} value={dashboardKwhFigure(summary.zev_totals.exported_kwh)} unit="kWh" />
                    </section>
                    {summary.zev_has_behind_meter_generation && <p className="muted">{t('behindMeter.zevNote')}</p>}
                    {/* The own system's figures are on My energy system; this note stands where they used to be. */}
                    {showOwnBlock && (summary.own_gross_energy || wantsOwnEnergyData) && <OwnSystemNote period={period} />}
                    {summary.participant_stats.length > 0 && (
                        <EnergyFlowCard
                            totals={summary.zev_totals}
                            participantStats={summary.participant_stats}
                            highlightParticipantIds={highlightParticipantIds}
                            zevName={selectedZevName}
                        />
                    )}
                    <BalanceChart
                        data={ownerChartData}
                        zevName={selectedZevName}
                        participantName={selectedParticipantName}
                        formatBucketLabel={formatBucketLabel}
                        formatBucketTooltipLabel={formatBucketTooltipLabel}
                        kwhTick={kwhTick}
                    />
                    {selectedParticipantId && summary.selected_gross_energy && !ownParticipantIds.includes(selectedParticipantId) && (
                        <OwnSystemNote period={period} participantId={selectedParticipantId} />
                    )}
                    <ParticipantTableCard
                        participantStats={summary.participant_stats}
                        selectedParticipantId={selectedParticipantId}
                        onSelect={setSelectedParticipantId}
                        ownParticipantIds={ownParticipantIds}
                    />
                </>
            )}
            {selectedParticipantId && (
                <HourlyProfileSection
                    query={hourlyProfileQuery}
                    data={hourlyProfileData}
                    participantName={selectedParticipantName}
                />
            )}
        </DashboardViews>
    )
}
