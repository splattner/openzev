import { lazy, Suspense, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { AppTabs } from '../../components/AppTabs'
import { ChoiceFilter } from '../../components/ChoiceFilter'
import { PageSkeleton } from '../../components/PageSkeleton'
import { PeriodSelector } from '../../components/PeriodSelector'
import { daysInPeriod, shiftIsoDate } from '../../lib/dates'
import { useBusinessDate } from '../../lib/useBusinessDate'
import { usePageNavigation } from '../../lib/usePageNavigation'
import { lastCompleteDays, type ComparisonMode } from '../analysis/consumption'
import { savingsPeriods, type DashboardBodyProps } from './dashboardShared'

const AnalysisPanel = lazy(async () => ({ default: (await import('../analysis/AnalysisPanel')).AnalysisPanel }))

const SavingsPanel = lazy(async () => ({ default: (await import('./SavingsPanel')).SavingsPanel }))

type Props = DashboardBodyProps & {
    participantFilter?: ReactNode
    participantId?: string
    resolution: ReactNode
    children: ReactNode
}

export function DashboardViews({ tab = 'balance', savingsScope, interval, period, periodReady, onPeriodChange, participantFilter, participantId, resolution, children }: Props) {
    const analysis = tab === 'analysis'
    const savings = tab === 'savings'
    const { t } = useTranslation()
    const today = useBusinessDate()
    const { searchParams, updateParams } = usePageNavigation()
    const days = periodReady ? daysInPeriod(period.from, period.to) : 28
    const weeks = Math.ceil(days / 7)
    const requested = searchParams.get('compare')
    const compare: ComparisonMode = requested === 'year' ? 'year'
        : days % 7 && requested !== 'previous' ? 'weeks' : 'previous'
    const overview = t(participantId !== undefined ? 'pages.analysis.balance' : 'nav.overview')
    const labels = { previous: t('savings.previous'), year: t('common.periodSelector.lastYear'), twelve: t('pages.analysis.trend') }
    const shortcuts = analysis ? [7, 28, 91].map(days => ({
        id: String(days), label: t('pages.analysis.lastDays', { days }), range: lastCompleteDays(today, days),
    })) : savings && interval ? Object.entries(savingsPeriods(today, interval))
        .map(([id, range]) => ({ id, label: labels[id as keyof typeof labels], range })) : undefined
    const stepRange = (direction: -1 | 1) => {
        const delta = direction * days
        return { from: shiftIsoDate(period.from, delta), to: shiftIsoDate(period.to, delta) }
    }

    return (
        <AppTabs
            value={tab}
            keepMounted={false}
            // The participant home route becomes Overview when switching to a managed ZEV.
            // Open Analysis on the shared dashboard route so that the tab stays available.
            onChange={tab => updateParams(params => {
                if (tab === 'analysis' || tab === 'savings') params.set('tab', tab)
                else params.delete('tab')
            }, { pathname: tab === 'analysis' || tab === 'savings' ? '/dashboard' : undefined, replace: false })}
        >
            <AppTabs.List>
                <AppTabs.Tab value="balance">{overview}</AppTabs.Tab>
                <AppTabs.Tab value="analysis">{t('nav.analysis')}</AppTabs.Tab>
                {savingsScope && <AppTabs.Tab value="savings">{t('savings.tab')}</AppTabs.Tab>}
            </AppTabs.List>
            <section className={analysis ? 'filter-bar analysis-filters' : 'filter-bar'}>
                {interval && (
                    <PeriodSelector
                        interval={interval} from={period.from} to={period.to} onChange={onPeriodChange}
                        shortcuts={shortcuts} stepRange={stepRange}
                    />
                )}
                {!savings && <div className="filter-bar-fields">
                    {participantFilter}
                    {analysis ? (
                        <div className="dashboard-filter">
                            <ChoiceFilter<ComparisonMode> showLabel
                                label={t('pages.analysis.compare')} value={compare}
                                options={[
                                    { value: 'previous', label: t('pages.analysis.previousDays', { count: days }) },
                                    ...(days % 7 ? [{ value: 'weeks' as const, label: t('pages.analysis.weeks', { count: weeks }) }] : []),
                                    { value: 'year', label: t('pages.analysis.weeks', { count: 52 }) },
                                ]}
                                onChange={value => updateParams(params => params.set('compare', value))}
                            />
                        </div>
                    ) : resolution}
                </div>}
            </section>
            <AppTabs.Panel value="balance">{children}</AppTabs.Panel>
            <AppTabs.Panel value="analysis">
                <Suspense fallback={<PageSkeleton variant="card" />}>
                    {periodReady && <AnalysisPanel period={period} compare={compare} participantId={participantId} onPeriodChange={onPeriodChange} />}
                </Suspense>
            </AppTabs.Panel>
            {savingsScope && (
                <AppTabs.Panel value="savings">
                    <Suspense fallback={<PageSkeleton variant="card" />}>
                        {periodReady && <SavingsPanel
                            key={[savingsScope.userId, savingsScope.zevId, savingsScope.canManage, ...savingsScope.participants.map(p => p.id)].join(':')}
                            {...savingsScope} period={period}
                        />}
                    </Suspense>
                </AppTabs.Panel>
            )}
        </AppTabs>
    )
}
