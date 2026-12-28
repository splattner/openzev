import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ChoiceFilter } from '../../components/ChoiceFilter'
import { Disclosure } from '../../components/Disclosure'
import { Notice } from '../../components/Notice'
import { PageState } from '../../components/PageState'
import { StatCard } from '../../components/StatCard'
import { TablePaginationFooter } from '../../components/TablePaginationFooter'
import { Toolbar } from '../../components/Toolbar'
import { fetchBoundaryInventory, fetchReconciliation } from '../../lib/api/boundary'
import { requestFailureMessage } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import type { BillingRange } from '../../lib/billingPeriod'
import { useCommunityAccess } from '../../lib/communityAccess'
import { checkStatement, MAX_GRID_DAYS, validGridTotal } from '../../lib/gridBalance'
import { daysInPeriod } from '../../lib/dates'
import { formatMeteringTimestamp } from '../../lib/meteringLabels'
import { formatKwh, formatPercent } from '../../lib/numbers'
import { useWriteScope, type WriteScopeGuard } from '../../lib/useWriteScope'
import type { BoundaryInventory, GridBalance, GridReconciliation } from '../../types/api'
import { GridImportDialog, GridSources, ProfileDialog } from './GridImports'

const PAGE_SIZE = 10

function kwh(value: string | null, signed = false) {
    if (value === null) return null
    return (signed && Number(value) > 0 ? '+' : '') + formatKwh(Number(value), { maxDecimals: 4 })
}

type Comparison = GridBalance | NonNullable<ReturnType<typeof checkStatement>>

/** Both sides as the operator and the internal meters report them. Their nets explain the difference. */
function Flows({ balance }: { balance: Comparison }) {
    const { t } = useTranslation()
    const net = (plus: string | null, minus: string | null) => formatKwh(Number(plus) - Number(minus), { maxDecimals: 4 })
    return <table className="grid-flows">
        <thead><tr>
            <th scope="col">kWh</th>
            <th scope="col">{t('pages.gridBalance.gridMeter')}</th>
            <th scope="col">{t('pages.gridBalance.internalMeters')}</th>
        </tr></thead>
        <tbody>
            <tr>
                <th scope="row">{t('pages.gridBalance.flowIn')}</th>
                <td>{kwh(balance.import_kwh)}</td><td>{kwh(balance.consumption_kwh)}</td>
            </tr>
            <tr>
                <th scope="row">{t('pages.gridBalance.flowOut')}</th>
                <td>{kwh(balance.export_kwh)}</td><td>{kwh(balance.production_kwh)}</td>
            </tr>
            <tr className="grid-flows-net">
                <th scope="row">{t('pages.gridBalance.flowNet')}</th>
                <td>{net(balance.import_kwh, balance.export_kwh)}</td>
                <td>{net(balance.consumption_kwh, balance.production_kwh)}</td>
            </tr>
        </tbody>
    </table>
}

function Verdict({ balance }: { balance: Comparison }) {
    const { t } = useTranslation()
    const partial = 'matched' in balance && balance.matched !== balance.expected
    const difference = Number(balance.residual_kwh)
    // Deviations that cancel out over the window would otherwise stay invisible.
    const hidden = 'absolute_residual_kwh' in balance && Number(balance.absolute_residual_kwh) > Math.abs(difference)
    return <p>
        {balance.warning && <strong className="overview-period-caution">{t('pages.gridBalance.review')} · </strong>}
        {difference === 0 ? t('pages.gridBalance.equal')
            : t(difference > 0 ? 'pages.gridBalance.more' : 'pages.gridBalance.less')}{' '}
        {partial ? t('pages.gridBalance.incomplete') : balance.deviation_pct === null ? t('pages.gridBalance.zero')
            : t('pages.gridBalance.ratio', { deviation: formatPercent(Number(balance.deviation_pct), { maxDecimals: 2 }) })}
        {hidden && ` ${t('pages.gridBalance.absolute', { value: kwh(balance.absolute_residual_kwh) })}`}
    </p>
}

function PeriodResult({ balance }: { balance: Comparison }) {
    const { t } = useTranslation()
    if (balance.residual_kwh === null) return <strong role="status">{t('pages.gridBalance.noMatch')}</strong>
    return <div className="grid-calculation" role="status">
        <div className="stat-grid stat-grid--wide">
            <StatCard flat label={t('pages.gridBalance.residual')}
                value={kwh(balance.residual_kwh, true)} unit="kWh" tone={balance.warning ? 'warning' : undefined} />
            {'matched' in balance && <StatCard flat label={t('pages.gridBalance.coverage')}
                value={`${balance.matched} / ${balance.expected}`} />}
        </div>
        <Verdict balance={balance} />
        <Flows balance={balance} />
    </div>
}

function Coverage({ balance }: { balance: GridBalance }) {
    const { t } = useTranslation()
    return <>
        {balance.missing_boundary > 0 && <p>{t('pages.gridBalance.missingBoundary', { count: balance.missing_boundary })}</p>}
        {balance.missing_internal > 0 && <p>{t('pages.gridBalance.missingInternal', { count: balance.missing_internal })}</p>}
        {balance.invalid > 0 && <p>{t('pages.gridBalance.invalid', { count: balance.invalid })}</p>}
        {balance.estimated > 0 && <p>{t('pages.gridBalance.estimated', { count: balance.estimated })}</p>}
    </>
}

function DailyResults({ days, hasGrid }: Pick<GridReconciliation, 'days'> & { hasGrid: boolean }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const [index, setIndex] = useState(0)
    const [showAll, setShowAll] = useState(false)
    // Replacement values are usable, so on their own they leave nothing to do. Without
    // any grid file its absence is one fact about the period, not one per day.
    const issues = days.filter(day => day.warning || day.missing_internal || day.invalid || (hasGrid && day.missing_boundary))
    const rows = showAll ? days : issues
    const page = Math.min(index, Math.max(0, Math.ceil(rows.length / PAGE_SIZE) - 1))
    return <section className="card">
        <Toolbar actions={issues.length < days.length && <button type="button" className="button button-secondary button-compact"
            onClick={() => { setShowAll(!showAll); setIndex(0) }}>
            {t(showAll ? 'pages.gridBalance.onlyIssues' : 'pages.gridBalance.showAll')}
        </button>}>
            <h3>{t(showAll ? 'pages.gridBalance.days' : 'pages.gridBalance.issues')} · {rows.length}</h3>
        </Toolbar>
        {rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map(day => (
            <Disclosure key={day.date} lazy className="grid-day" summary={
                <span className="grid-day-summary">
                    <span>{formatShortDate(day.date, settings)}</span>
                    {day.estimated > 0 && <span className="muted">{t('pages.gridBalance.replacement')}</span>}
                    <strong className={day.warning ? 'overview-period-caution' : undefined}>
                        {day.matched === day.expected ? `${kwh(day.residual_kwh, true)} kWh`
                            : t('pages.gridBalance.dayCoverage', { matched: day.matched, expected: day.expected })}
                    </strong>
                </span>
            }>
                <div className="grid-calculation">
                    <Coverage balance={day} />
                    {day.first_grid_gap && <p>{t('pages.gridBalance.firstGap', { date: formatMeteringTimestamp(day.first_grid_gap, settings) })}</p>}
                    {day.missing_meter_ids.length > 0 && <p>{t('pages.gridBalance.missingMeters', { ids: day.missing_meter_ids.join(', ') })}</p>}
                    {day.invalid_meter_ids.length > 0 && <p>{t('pages.gridBalance.invalidMeters', { ids: day.invalid_meter_ids.join(', ') })}</p>}
                    {day.meter_ids.length > 0 && <p>{t('pages.gridBalance.meters', { ids: day.meter_ids.join(', ') })}</p>}
                    {day.residual_kwh === null ? <p>{t('pages.gridBalance.noMatch')}</p> : <>
                        {day.matched !== day.expected &&
                            <p>{t('pages.gridBalance.residual')}: <strong>{kwh(day.residual_kwh, true)} kWh</strong></p>}
                        <Verdict balance={day} />
                        <Flows balance={day} />
                    </>}
                </div>
            </Disclosure>
        ))}
        <TablePaginationFooter pageIndex={page} pageSize={PAGE_SIZE} rowCount={rows.length} onPageChange={setIndex} />
    </section>
}

function DirectionGaps({ days, guard }: Pick<GridReconciliation, 'days'> & { guard: WriteScopeGuard<string> }) {
    const { t } = useTranslation()
    const [edit, setEdit] = useState<BoundaryInventory['meters'][number] | null>(null)
    const gaps = new Map<string, Set<string>>()
    for (const day of days) {
        for (const [id, directions] of Object.entries(day.missing_directions)) {
            const missing = gaps.get(id) ?? new Set<string>()
            for (const direction of directions) missing.add(direction)
            gaps.set(id, missing)
        }
    }
    const { selectedZevId, canWrite } = guard.scope
    const inventory = useQuery({
        queryKey: queryKeys.metering.boundary(selectedZevId),
        queryFn: () => fetchBoundaryInventory(selectedZevId, 1),
        enabled: canWrite && gaps.size > 0,
    })
    if (!gaps.size) return null
    return <div className="grid-calculation">
        <p>{t('pages.gridBalance.pairedHelp')}</p>
        {Array.from(gaps, ([id, directions]) => {
            const meter = canWrite && inventory.data?.meters.find(row => row.meter_id === id)
            return <div className="grid-internal" key={id}>
                <span>{t('pages.gridBalance.missingChannel', { id, channels: [...directions].sort().join(', ') })}</span>
                {meter && <button type="button" className="button button-compact button-secondary"
                    onClick={() => setEdit(meter)}>{t('common.editNamed', { name: id })}</button>}
            </div>
        })}
        {canWrite && edit && <ProfileDialog guard={guard} meter={edit} close={() => setEdit(null)} />}
    </div>
}

function Report({ report, period, guard, quick, onImported }: {
    report: GridReconciliation; period: BillingRange; guard: WriteScopeGuard<string>; quick: boolean; onImported: () => void
}) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { canWrite } = guard.scope
    const [upload, setUpload] = useState(false)
    const { days, total, threshold_pct, minimum_kwh } = report
    const hasGrid = days.some(day => day.meter_ids.length)
    const [incoming, setIncoming] = useState('')
    const [outgoing, setOutgoing] = useState('')
    const statement = checkStatement(report, incoming, outgoing)
    const firstGap = days.find(day => day.first_grid_gap)?.first_grid_gap
    const importButton = <button type="button" className="button button-secondary button-compact" onClick={() => setUpload(true)}>
        {t(hasGrid ? 'pages.gridBalance.fill' : 'pages.gridBalance.import')}
    </button>
    const checkQuality = <Link className="button button-secondary button-compact"
        to={`/metering/quality?period_start=${period.from}&period_end=${period.to}`}>{t('pages.gridBalance.quality')}</Link>
    return <>
        <section className="card form-section">
            {quick && !report.internal && <Notice tone="warning" actions={checkQuality}>{t('pages.gridBalance.needInternal')}</Notice>}
            {quick && report.internal && <>
                <p className="grid-instruction">{t('pages.gridBalance.statement')}</p>
                <div className="form-grid">
                    <label>
                        <span>{t('pages.gridBalance.incoming')}</span>
                        <input inputMode="decimal" autoComplete="off" value={incoming} onChange={event => setIncoming(event.target.value)}
                            aria-invalid={!!incoming && !validGridTotal(incoming)} />
                    </label>
                    <label>
                        <span>{t('pages.gridBalance.outgoing')}</span>
                        <input inputMode="decimal" autoComplete="off" value={outgoing} onChange={event => setOutgoing(event.target.value)}
                            aria-invalid={!!outgoing && !validGridTotal(outgoing)} />
                    </label>
                </div>
                {((incoming && !validGridTotal(incoming)) || (outgoing && !validGridTotal(outgoing))) &&
                    <p className="field-error">{t('pages.gridBalance.invalidTotal')}</p>}
                {statement && <PeriodResult balance={statement} />}
            </>}
            {!quick && hasGrid && <PeriodResult balance={total} />}
            {!quick && !hasGrid && <Toolbar actions={canWrite && importButton}>
                <p className="grid-instruction">{t(canWrite ? 'pages.gridBalance.start' : 'pages.gridBalance.startViewer')}</p>
            </Toolbar>}
            {!quick && (hasGrid ? total.matched !== total.expected || total.estimated > 0 : !report.internal) && <Toolbar actions={<>
                {hasGrid && firstGap && canWrite && importButton}
                {!report.internal && checkQuality}
            </>}>
                <div className="grid-calculation">
                    <Coverage balance={hasGrid ? total : { ...total, missing_boundary: 0 }} />
                    {hasGrid && firstGap && <p>{t('pages.gridBalance.firstGap', { date: formatMeteringTimestamp(firstGap, settings) })}</p>}
                </div>
            </Toolbar>}
            {!report.internal && <DirectionGaps days={days} guard={guard} />}
            <p className="grid-limits">{t('pages.gridBalance.threshold', {
                threshold: formatPercent(Number(threshold_pct), { maxDecimals: 2 }), minimum: kwh(minimum_kwh),
            })}</p>
        </section>
        {upload && canWrite && <GridImportDialog guard={guard} close={() => setUpload(false)} saved={onImported} />}
        {!quick && (hasGrid || !report.internal) && <DailyResults days={days} hasGrid={hasGrid} />}
    </>
}

export function GridBalancePanel({ zevId, period, selector }: { zevId: string; period: BillingRange; selector: ReactNode }) {
    const [mode, setMode] = useState<'quick' | 'detail' | null>(null)
    const { t } = useTranslation()
    const { user } = useAuth()
    const { canWriteSelectedCommunity } = useCommunityAccess()
    const guard = useWriteScope({ selectedZevId: zevId, canWrite: canWriteSelectedCommunity, accountId: user?.id }, t('common.error'))
    const tooLong = daysInPeriod(period.from, period.to) > MAX_GRID_DAYS
    const query = useQuery({
        queryKey: queryKeys.metering.reconciliation(zevId, period.from, period.to),
        queryFn: ({ signal }) => fetchReconciliation(zevId, period.from, period.to, signal),
        enabled: !tooLong,
    })
    const quick = mode ? mode === 'quick' : !!query.data?.internal && !query.data.days.some(day => day.meter_ids.length)
    const showImported = () => setMode('detail')
    return <div className="page-stack">
        <section className="filter-bar analysis-filters">
            {selector}
            {query.data && <div className="filter-bar-fields">
                <div className="dashboard-filter">
                    <ChoiceFilter<'quick' | 'detail'> showLabel
                        label={t('pages.gridBalance.method')} value={quick ? 'quick' : 'detail'}
                        options={[
                            { value: 'quick', label: t('pages.gridBalance.quick') },
                            { value: 'detail', label: t('pages.gridBalance.detail') },
                        ]}
                        onChange={setMode}
                    />
                </div>
            </div>}
        </section>
        {tooLong && <Notice tone="warning">{t('pages.gridBalance.periodError')}</Notice>}
        <PageState isLoading={query.isLoading} isError={query.isLoadingError}
            error={query.error && requestFailureMessage(query.error, t)}
            onRetry={() => void query.refetch()} isRetrying={query.isFetching} skeleton="lines">
            {query.isRefetchError && <Notice tone="warning" onRetry={() => void query.refetch()}
                isRetrying={query.isFetching}>{t('common.refreshError')}</Notice>}
            {/* Typed totals and open dialogs belong to one period. */}
            {query.data && <Report key={`${period.from}:${period.to}`} report={query.data} period={period} guard={guard}
                quick={quick} onImported={showImported} />}
        </PageState>
        <GridSources key={`${user?.id}/${canWriteSelectedCommunity}`} guard={guard} onImported={showImported} />
    </div>
}
