import { useMemo, useState } from 'react'
import { useAppSettings } from '../../lib/appSettings'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { readingErrorKey } from '../../lib/api/errors'
import { useReadingData } from '../../lib/useReadingData'
import { fetchHourlyProfile, fetchMeteringDashboardSummary } from '../../lib/api/metering'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatKwh, formatPercentFigure } from '../../lib/numbers'
import { dashboardKwhFigure, fromZevRate, kwhTick } from '../../lib/dashboardFormatting'
import { useAuth } from '../../lib/auth'
import { useManagedZev } from '../../lib/managedZev'
import { useEnergyDataEligibility } from '../../lib/supplementary'
import { ChoiceFilter } from '../../components/ChoiceFilter'
import { WrappingSelect } from '../../components/WrappingSelect'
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
import type { ZevOwnerDashboardSummary } from '../../types/api'
import { participantSites, type ParticipantSite } from './participantSites'

function participantSite(row: ZevOwnerDashboardSummary['participant_stats'][number]): ParticipantSite {
    return { id: row.participant_id, name: row.participant_name, meters: row.meters, valid_from: row.valid_from }
}

export function ManagementDashboardBody(props: DashboardBodyProps) {
    const { period, periodReady, tab = 'balance' } = props
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { user } = useAuth()
    const { selectedZevId, selectedZev } = useManagedZev()
    const energyData = useEnergyDataEligibility()

    const [bucket, setBucket] = useState<DashboardBucket>('day')
    const [selection, setSelection] = useState<{ zev: typeof selectedZevId; site: ParticipantSite } | null>(null)
    if (selection && selection.zev !== selectedZevId) setSelection(null)
    // Derive before queries run, so a community switch cannot request the old participant.
    const selectedSite = selection?.zev === selectedZevId ? selection?.site : undefined
    const selectedParticipantId = selectedSite?.id ?? ''
    const { formatBucketLabel, formatBucketTooltipLabel } = useBucketLabelFormatters(bucket)

    // Analysis needs the participant list even when Balance was set to hours.
    const summaryBucket = tab === 'analysis' ? 'day' : bucket
    const summaryQuery = useQuery({
        queryKey: queryKeys.metering.dashboardSummary({
            role: user?.role,
            zevId: selectedZevId,
            participantId: selectedParticipantId,
            from: period.from,
            to: period.to,
            bucket: summaryBucket,
        }),
        queryFn: () =>
            fetchMeteringDashboardSummary({
                dateFrom: period.from,
                dateTo: period.to,
                bucket: summaryBucket,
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

    const readingError = readingErrorKey(summaryQuery.error)
    const summary = useReadingData(summaryQuery)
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
    const optionRows = rows ?? (summaryQuery.isLoading && lastOptions.zev === selectedZevId ? lastOptions.rows : undefined)
    // Rebuild labels in the current language, including a choice absent from this period.
    const { participantOptions, participantStats } = useMemo(() => {
        const current = optionRows ?? []
        const choices = current.map(participantSite)
        const retained = selectedSite && !choices.some(site => site.id === selectedSite.id)
        if (retained) choices.unshift(selectedSite)
        const sites = participantSites(choices, true, settings, t)
        const participantStats = current.map((row, index) => ({
            ...row, participant_name: sites[index + (retained ? 1 : 0)].label,
        }))
        const participantOptions = [
            { value: '', label: t('pages.dashboard.allParticipants'), name: undefined },
            ...sites.map(({ id, label: name }) => ({
                value: id, name, label: ownParticipantIds.includes(id) ? `${name} (${t('pages.dashboard.youBadge')})` : name,
            })),
        ]
        return { participantOptions, participantStats }
    }, [optionRows, selectedSite, settings, t, ownParticipantIds])
    const selectedOption = participantOptions.find(option => option.value === selectedParticipantId) ?? participantOptions[0]
    function setSelectedParticipantId(id: string) {
        const row = optionRows?.find(entry => entry.participant_id === id)
        setSelection(row ? { zev: selectedZevId, site: participantSite(row) } : null)
    }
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
    const profile = useReadingData(hourlyProfileQuery, readingError ? summaryQuery.errorUpdatedAt : undefined)
    const hourlyProfileData = useHourlyProfileRows(profile?.hourly_profile)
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
                    <WrappingSelect value={selectedParticipantId} onChange={(e) => setSelectedParticipantId(e.target.value)}
                        selectedLabel={selectedOption.label}>
                        {participantOptions.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
                    </WrappingSelect>
                </label>
            )}
            resolution={<ResolutionSelect value={bucket} onChange={setBucket} />}
        >
            {summaryQuery.isLoading && <PageSkeleton variant="kpiRow" />}
            {readingError ? <Notice tone="warning">{t(readingError)}</Notice> : summaryQuery.isError && (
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
                    {showOwnBlock && (summary.own_gross_energy || wantsOwnEnergyData) && <OwnSystemNote period={period} />}
                    {summary.participant_stats.length > 0 && (
                        <EnergyFlowCard
                            totals={summary.zev_totals}
                            participantStats={participantStats}
                            highlightParticipantIds={highlightParticipantIds}
                            zevName={selectedZevName}
                        />
                    )}
                    <BalanceChart
                        data={ownerChartData}
                        zevName={selectedZevName}
                        participantName={selectedOption.name}
                        formatBucketLabel={formatBucketLabel}
                        formatBucketTooltipLabel={formatBucketTooltipLabel}
                        kwhTick={kwhTick}
                    />
                    {selectedParticipantId && summary.selected_gross_energy && !ownParticipantIds.includes(selectedParticipantId) && (
                        <OwnSystemNote period={period} participantId={selectedParticipantId} />
                    )}
                    <ParticipantTableCard
                        participantStats={participantStats}
                        selectedParticipantId={selectedParticipantId}
                        onSelect={setSelectedParticipantId}
                        ownParticipantIds={ownParticipantIds}
                    />
                </>
            )}
            {!readingError && selectedParticipantId && (
                <HourlyProfileSection
                    query={hourlyProfileQuery}
                    data={hourlyProfileData}
                    participantName={selectedOption.name}
                />
            )}
        </DashboardViews>
    )
}
