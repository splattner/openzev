import { lazy, Suspense, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { AppTabs } from '../../components/AppTabs'
import { ChoiceFilter } from '../../components/ChoiceFilter'
import { PageSkeleton } from '../../components/PageSkeleton'
import { PeriodSelector } from '../../components/PeriodSelector'
import { isBillingAlignedPeriod, shiftBillingPeriod, type BillingRange } from '../../lib/billingPeriod'
import { useBusinessDate } from '../../lib/useBusinessDate'
import { usePageNavigation } from '../../lib/usePageNavigation'
import { MAX_DAYS, type ComparisonMode } from '../analysis/consumption'
import { analysisPeriod, analysisShortcuts } from '../analysis/periods'
import { savingsPeriods, type DashboardBodyProps } from './dashboardShared'

const AnalysisPanel = lazy(async () => ({ default: (await import('../analysis/AnalysisPanel')).AnalysisPanel }))

const SavingsPanel = lazy(async () => ({ default: (await import('./SavingsPanel')).SavingsPanel }))

const GridBalancePanel = lazy(async () => ({ default: (await import('./GridBalancePanel')).GridBalancePanel }))

type Props = DashboardBodyProps & {
    participantFilter?: ReactNode
    participantId?: string
    resolution: ReactNode
    children: ReactNode
}

export function DashboardViews({ tab = 'balance', savingsScope, gridZevId, interval, period, periodReady, onPeriodChange, participantFilter, participantId, resolution, children }: Props) {
    const analysis = tab === 'analysis'
    const grid = tab === 'grid-balance'
    const savings = tab === 'savings'
    const { t } = useTranslation()
    const today = useBusinessDate()
    const { searchParams, updateParams } = usePageNavigation()
    const { days, calendar, active, compare, offerWeeks, step, stepPreset } = analysisPeriod(period, today, interval, analysis ? searchParams : undefined)
    const weeks = Math.ceil(days / 7)
    const overview = t(participantId !== undefined ? 'pages.analysis.balance' : 'nav.overview')
    const labels: Record<string, string> = {
        previous: t('savings.previous'), year: t('common.periodSelector.lastYear'), twelve: t('pages.analysis.trend'),
        month: t('common.periodSelector.lastMonth'), quarter: t('common.periodSelector.lastQuarter'), billing: t('savings.previous'),
    }
    function selectShortcut(range: BillingRange, id: string) {
        onPeriodChange(range, ['28', '91', 'billing'].includes(id) ? id : undefined)
    }
    const stepPeriod = (range: BillingRange) => onPeriodChange(range, stepPreset(range))
    const shortcuts = analysis && interval ? analysisShortcuts(today, interval).map(({ id, range }) => ({
        id, range, label: labels[id] ?? t('pages.analysis.lastDays', { days: Number(id) }),
    })) : savings && interval ? Object.entries(savingsPeriods(today, interval))
        .map(([id, range]) => ({ id, label: labels[id], range })) : undefined

    const gridInterval = grid && periodReady && (['annual', 'quarterly', 'monthly'] as const)
        .find(unit => isBillingAlignedPeriod(period.from, period.to, unit))
    const selector = interval && (
        <PeriodSelector
            interval={interval} from={period.from} to={period.to} onChange={onPeriodChange}
            shortcuts={shortcuts} activeShortcut={analysis ? active : undefined}
            onShortcut={analysis ? selectShortcut : undefined}
            stepRange={gridInterval ? direction => shiftBillingPeriod(period.from, gridInterval, direction) : step}
            onStep={analysis && days <= MAX_DAYS ? stepPeriod : undefined}
        />
    )

    return (
        <AppTabs
            value={tab}
            keepMounted={false}
            // The participant home route becomes Overview when switching to a managed ZEV.
            // Open Analysis on the shared dashboard route so that the tab stays available.
            onChange={tab => updateParams(params => {
                if (tab && tab !== 'balance') params.set('tab', tab)
                else params.delete('tab')
            }, { pathname: tab && tab !== 'balance' ? '/dashboard' : undefined, replace: false })}
        >
            <AppTabs.List className={gridZevId && savingsScope ? 'dashboard-tabs-full' : undefined}>
                <AppTabs.Tab value="balance">{overview}</AppTabs.Tab>
                <AppTabs.Tab value="analysis">{t('nav.analysis')}</AppTabs.Tab>
                {savingsScope && <AppTabs.Tab value="savings">{t('savings.tab')}</AppTabs.Tab>}
                {gridZevId && <AppTabs.Tab value="grid-balance">{t('pages.gridBalance.title')}</AppTabs.Tab>}
            </AppTabs.List>
            {!grid && <section className={analysis ? 'filter-bar analysis-filters' : 'filter-bar'}>
                {selector}
                {!savings && <div className="filter-bar-fields">
                    {participantFilter}
                    {analysis ? periodReady && (
                        <div className="dashboard-filter">
                            <ChoiceFilter<ComparisonMode> showLabel
                                label={t('pages.analysis.compare')} value={compare}
                                options={[
                                    { value: 'previous', label: calendar ? t('pages.analysis.previous') : t('pages.analysis.previousDays', { count: days }) },
                                    ...(offerWeeks ? [{ value: 'weeks' as const, label: t('pages.analysis.weeks', { count: weeks }) }] : []),
                                    { value: 'year', label: t('pages.analysis.weeks', { count: 52 }) },
                                ]}
                                onChange={value => updateParams(params => params.set('compare', value))}
                            />
                        </div>
                    ) : resolution}
                </div>}
            </section>}
            <AppTabs.Panel value="balance">{children}</AppTabs.Panel>
            <AppTabs.Panel value="analysis">
                <Suspense fallback={<PageSkeleton variant="card" />}>
                    {periodReady && <AnalysisPanel period={period} compare={compare} calendar={calendar} participantId={participantId}
                        onPrevious={() => stepPeriod(step(-1))} onReset={range => onPeriodChange(range, '28')} />}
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
            {gridZevId && <AppTabs.Panel value="grid-balance">
                <Suspense fallback={<PageSkeleton variant="card" />}>
                    {periodReady && <GridBalancePanel key={gridZevId}
                        zevId={gridZevId} period={period} selector={selector} />}
                </Suspense>
            </AppTabs.Panel>}
        </AppTabs>
    )
}
