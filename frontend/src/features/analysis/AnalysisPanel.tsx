import { useMemo, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Disclosure } from '../../components/Disclosure'
import { EmptyState } from '../../components/EmptyState'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { useCommunityAccess } from '../../lib/communityAccess'
import { daysInPeriod } from '../../lib/dates'
import { useBusinessDate } from '../../lib/useBusinessDate'
import { useManagedZev } from '../../lib/managedZev'
import type { BillingRange } from '../../lib/billingPeriod'
import { type ComparisonMode, comparisonPeriod, compareConsumption, lastCompleteDays, MAX_DAYS, trendPeriod } from './consumption'
import { type ConsumptionAccess, exceedsBudget, useConsumption, useMonthlyTrend } from './useConsumption'
import { ConsumptionHeatmap } from './ConsumptionHeatmap'
import { EnergyProfiles, PersonalProfile } from './EnergyProfiles'
import { ChangeSummary } from './ChangeSummary'
import { CommunityFeedIn } from './CommunityFeedIn'
import { MonthlyTrend } from './MonthlyTrend'
import { PeriodSummary } from './PeriodSummary'
import { LoadDuration } from './LoadDuration'

interface Props {
    period: BillingRange
    compare: ComparisonMode
    calendar?: 'monthly' | 'quarterly'
    participantId?: string
    onPrevious: () => void
    onReset: (period: BillingRange) => void
}

export function AnalysisPanel({ period, compare, calendar, participantId, onPrevious, onReset }: Props) {
    const { t } = useTranslation()
    const today = useBusinessDate()
    const { user } = useAuth()
    const { selectedZevId } = useManagedZev()
    const { isZevScope, shellRole } = useCommunityAccess()
    const membership = user?.memberships?.find(item => item.zev === selectedZevId)
    const personal = shellRole === 'participant' && membership && !membership.zev_disabled
        ? membership.participants.filter(row => row.live).map(row => row.id)
        : []
    if (!user || !selectedZevId || (!isZevScope && !personal.length)) {
        return <Notice tone="warning">{t('pages.analysis.denied')}</Notice>
    }
    const participants = isZevScope ? (participantId ? [participantId] : []) : personal
    const access: ConsumptionAccess = {
        userId: user.id, zevId: selectedZevId, communityAccess: isZevScope,
        scope: participants.length ? 'participant' : 'zev', participants,
    }
    const scopeKey = [user.id, selectedZevId, shellRole, ...participants].join(':')
    const trend = (
        <Disclosure key={scopeKey} summary={t('pages.analysis.trend')} lazy>
            <TrendResults access={access} period={trendPeriod(period.to, today)} />
        </Disclosure>
    )
    if (daysInPeriod(period.from, period.to) > MAX_DAYS) {
        return (
            <section className="card analysis-card">
                <Notice tone="warning" actions={
                    <button className="button button-secondary" onClick={() => onReset(lastCompleteDays(today, 28))}>
                        {t('pages.analysis.lastDays', { days: 28 })}
                    </button>
                }>{t('pages.analysis.limit', { days: MAX_DAYS })}</Notice>
                {trend}
            </section>
        )
    }

    return (
        <AnalysisResults
            key={scopeKey} access={access} period={period} earlier={comparisonPeriod(period, compare, calendar)}
            totals={!!calendar && compare === 'previous'}
            onPrevious={onPrevious}
            trend={trend}
        />
    )
}

interface ResultsProps {
    access: ConsumptionAccess
    period: BillingRange
    earlier: BillingRange
    totals: boolean
    onPrevious: () => void
    trend: ReactNode
}

function AnalysisResults({ access, period, earlier, totals, onPrevious, trend }: ResultsProps) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const selected = useConsumption(access, period)
    const comparison = useConsumption(access, earlier)
    const drillDown = access.communityAccess && access.scope === 'participant'
    const community = useConsumption({ ...access, scope: 'zev', participants: [] }, period, drillDown)
    const matched = useMemo(() => !totals && selected.data && comparison.data
        ? compareConsumption(selected.data, comparison.data) : null, [totals, selected.data, comparison.data])
    const rangeLabel = ({ from, to }: BillingRange) => from === to ? formatShortDate(from, settings)
        : `${formatShortDate(from, settings)} – ${formatShortDate(to, settings)}`

    if (selected.denied || comparison.denied || (drillDown && community.denied)) return <Notice tone="error">{t('pages.analysis.denied')}</Notice>
    if (!selected.data) return <>
        <QueryFeedback query={selected} />
        <section key="explore" className="card analysis-card analysis-explore">{trend}</section>
    </>

    const data = selected.data
    const empty = data.hours.size === 0
    const selectedLabel = rangeLabel(period)
    const earlierLabel = rangeLabel(earlier)
    const comparable = matched?.current.count ? matched : null
    const feedIn = drillDown ? community : selected
    const exports = access.communityAccess && (
        <div>
            {drillDown && <QueryFeedback query={community} insideCard />}
            {feedIn.data && <CommunityFeedIn data={feedIn.data} />}
        </div>
    )
    return (
        <>
            <QueryFeedback query={selected} />
            {(data.hasDaily || comparison.data?.hasDaily) && <Notice tone="warning">{t('pages.analysis.dailyLoadCoverage')}</Notice>}
            {!empty && !access.communityAccess && <PersonalProfile data={data} label={selectedLabel} />}
            {(!empty || totals) && (comparison.readingError
                ? <Notice tone="warning"><strong>{earlierLabel}</strong> · {t(comparison.readingError)}</Notice>
                : <QueryFeedback query={comparison} />)}
            {totals && comparison.data && (
                <PeriodSummary
                    selected={{ range: period, label: selectedLabel, data }}
                    earlier={{ range: earlier, label: earlierLabel, data: comparison.data }}
                    communityAccess={access.communityAccess}
                />
            )}
            {empty ? (
                <>
                    <EmptyState
                        titleKey="pages.analysis.empty"
                        actions={[{ labelKey: 'pages.analysis.previous', onClick: onPrevious, variant: 'secondary' }]}
                    />
                    {exports && <section className="card analysis-card">{exports}</section>}
                </>
            ) : (
                <>
                    {!totals && comparison.data && (comparable ? (
                        <ChangeSummary
                            comparison={comparable} selectedLabel={selectedLabel} earlierLabel={earlierLabel}
                            qualityUrl={access.communityAccess ? `/metering/quality?period_start=${period.from}&period_end=${period.to}` : undefined}
                        />
                    ) : <Notice tone="warning">{t(comparison.data.hours.size ? 'pages.analysis.noMatch' : 'pages.analysis.noComparison', { period: earlierLabel })}</Notice>)}
                    <ConsumptionHeatmap
                        key={period.from + period.to}
                        data={data}
                        earlier={comparison.data}
                        comparison={comparable}
                        feedIn={exports}
                    />
                    <LoadDuration data={data} />
                </>
            )}
            <section key="explore" className="card analysis-card analysis-explore">
                {comparable && (
                    <Disclosure summary={t('pages.analysis.sources')} lazy>
                        <p className="muted">{t('pages.analysis.profile')}</p>
                        <EnergyProfiles profiles={[
                            { label: selectedLabel, data: comparable.current },
                            { label: earlierLabel, data: comparable.earlier },
                        ]} />
                    </Disclosure>
                )}
                {trend}
            </section>
        </>
    )
}

function TrendResults({ access, period }: { access: ConsumptionAccess; period: BillingRange }) {
    const { t } = useTranslation()
    const query = useMonthlyTrend(access, period)
    if (query.denied) return <Notice tone="error">{t('pages.analysis.denied')}</Notice>
    return <>
        <QueryFeedback query={query} insideCard trend />
        {query.data && <MonthlyTrend months={query.data} />}
    </>
}

function QueryFeedback({ query, insideCard, trend }: { query: ReturnType<typeof useConsumption> | ReturnType<typeof useMonthlyTrend>; insideCard?: boolean; trend?: boolean }) {
    const { t } = useTranslation()
    if (query.isPending) {
        return <div role="status" aria-label={t('common.loading')}><PageSkeleton variant={insideCard ? 'lines' : 'card'} /></div>
    }
    if (!query.isError) return null
    if (query.readingError) return <Notice tone="warning">{t(query.readingError)}</Notice>
    const limited = exceedsBudget(query.error)
    const sizeMessage = trend ? 'pages.analysis.trendLimit' : 'pages.analysis.tooLarge'
    return (
        <Notice tone="error" onRetry={limited ? undefined : () => void query.refetch()} isRetrying={query.isFetching}>
            {t(limited ? sizeMessage : 'pages.dashboard.failedAnalytics')}
        </Notice>
    )
}
