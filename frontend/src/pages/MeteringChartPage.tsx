import { useQuery } from '@tanstack/react-query'
import { AppTabs } from '../components/AppTabs'
import { useCallback, useEffect, useId, useMemo, useState } from 'react'
import { DataTable, type ColumnDef } from '../components/DataTable'
import { EmptyState } from '../components/EmptyState'
import { PageSkeleton } from '../components/PageSkeleton'
import { StatCard } from '../components/StatCard'
import { ImportsContent } from './ImportsPage'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { MeteringAlertPreference } from '../features/meteringPoints/MeteringAlertPreference'
import { MeteringChart } from '../features/meteringPoints/MeteringChart'
import { fetchZevs, fetchMeteringPoints } from '../lib/api/zev'
import { fetchChartData, fetchMeteringDataQualityStatus } from '../lib/api/metering'
import { formatApiError } from '../lib/api/errors'
import { queryKeys } from '../lib/api/queryKeys'
import { PeriodSelector } from '../components/PeriodSelector'
import { RawMeteringTable } from '../components/RawMeteringTable'
import { useAuth } from '../lib/auth'
import { ServiceWindows } from '../features/meteringPoints/ServiceWindows'
import { useManagedZev } from '../lib/managedZev'
import { useCommunityAccess, useScopeNote } from '../lib/communityAccess'
import {
    firstAlignedBillingPeriod,
    type BillingInterval,
} from '../lib/billingPeriod'
import { readBillingPeriodParams, useBillingPeriodParams } from '../lib/useBillingPeriodParams'
import { usePageNavigation } from '../lib/usePageNavigation'
import { formatShortDate, useAppSettings } from '../lib/appSettings'
import { formatBusinessIsoDate } from '../lib/dates'
import { formatKwh, formatPercent } from '../lib/numbers'
import { formatMeteringBucketDetail, meteringGapDays, meteringPointOptionLabel, outReadingLabelKey } from '../lib/meteringLabels'
import type { ChartDataPoint, DataQualitySeverity, MeteringPoint, MeteringPointDataQuality } from '../types/api'
import { CHART_LOCAL, DIVERGING_POSITIVE, NEGATIVE_COLOR } from '../lib/chartTokens'
import { selectedCommunityName } from '../lib/membership'
import { PageHeader } from '../components/PageHeader'
import { ScopeGuard } from '../components/ScopeGuard'
import { Notice } from '../components/Notice'
import { MeteringGapsModal } from '../features/meteringPoints/MeteringGapsModal'

/**
 * `data.length` is a count of chart *buckets*, not readings — the raw-data
 * table right below reports far more (e.g. 24 readings/day), so the label
 * has to say which one it is instead of a bare "Data points" (#645).
 */
const BUCKET_COUNT_LABEL_KEY: Record<'day' | 'hour' | 'month', string> = {
    day: 'pages.meteringData.stats.daysShown',
    hour: 'pages.meteringData.stats.hoursShown',
    month: 'pages.meteringData.stats.monthsShown',
}

const SEVERITY_LABELS = {
    green: { tone: 'success', label: 'meteringDataQuality.severityGreen', hint: 'meteringDataQuality.severityGreenHint' },
    yellow: { tone: 'warning', label: 'meteringDataQuality.severityYellow', hint: 'meteringDataQuality.severityYellowHint' },
    red: { tone: 'danger', label: 'meteringDataQuality.severityRed', hint: 'meteringDataQuality.severityRedHint' },
} as const

/** Sortable numeric proxy for severity — worst first, so sorting the Status
 * column ascending brings the red rows to the top (#648). */
const SEVERITY_RANK: Record<DataQualitySeverity, number> = { red: 0, yellow: 1, green: 2 }

function totalGapDays(mp: MeteringPointDataQuality): number {
    return mp.gaps.reduce((sum, gap) => sum + gap.duration_days, 0)
}

/** The active Data Quality severity filter from `?quality_severity=`, or
 * `'all'` if absent/invalid — a URL is never trusted input (#648). */
export function readSeverityFilter(searchParams: URLSearchParams): DataQualitySeverity | 'all' {
    const raw = searchParams.get('quality_severity')
    return raw === 'red' || raw === 'yellow' || raw === 'green' ? raw : 'all'
}

/**
 * The Data Quality rows to render: narrowed to `severityFilter` (or all of
 * them), each carrying a numeric `severityRank` so the Status column can be
 * sorted worst-first (#648).
 */
export function filterAndRankQualityRows(
    points: MeteringPointDataQuality[],
    severityFilter: DataQualitySeverity | 'all',
): Array<MeteringPointDataQuality & { severityRank: number }> {
    const filtered = severityFilter === 'all' ? points : points.filter((mp) => mp.severity === severityFilter)
    return filtered.map((mp) => ({ ...mp, severityRank: SEVERITY_RANK[mp.severity] }))
}

/**
 * Prefer period_start and period_end whenever either is present. Only fall back to the legacy
 * from/to pair if both are absent. Reject incomplete, invalid or reversed ranges.
 */
export function readPeriodFromSearchParams(searchParams: URLSearchParams): { from: string; to: string } | null {
    return readBillingPeriodParams(searchParams, true)
}

/**
 * Use the business timezone for both reading timestamps when offering a jump to a period with
 * data. A meter with no readings has no range (#642).
 */
export function meteringPointDataRange(
    mp: Pick<MeteringPoint, 'first_reading_at' | 'last_reading_at'> | undefined,
): { from: string; to: string } | null {
    if (!mp?.first_reading_at || !mp.last_reading_at) {
        return null
    }
    return {
        from: formatBusinessIsoDate(new Date(mp.first_reading_at)),
        to: formatBusinessIsoDate(new Date(mp.last_reading_at)),
    }
}

/**
 * The chart bucket with the highest value for `field`, or `null` for an
 * empty chart. 91 near-identical daily rows tell you nothing at a glance —
 * this is what lets a stat badge say which one actually stands out (#651).
 */
export function peakChartPoint(
    data: ChartDataPoint[],
    field: 'in_kwh' | 'out_kwh',
): ChartDataPoint | null {
    if (data.length === 0) {
        return null
    }
    return data.reduce((peak, point) => (point[field] > peak[field] ? point : peak), data[0])
}

/**
 * Sentinel `<select>` value for "every meter in the managed ZEV, summed" —
 * a community aggregate, not a meter ID.
 */
export const ALL_METERING_POINTS_VALUE = '__zev_total__'

/**
 * Resolve `?metering_point=` against scope and the meter inventory. The
 * whole-community sentinel needs only management scope and a selected
 * community; real meter IDs need the resolved list. While a requested real
 * meter is still resolving, callers show loading — never "no point selected".
 */
export function resolveMeterSelection({
    requestedMpId,
    meterListResolved,
    meteringPointIds,
    isManagedScope,
    selectedZevId,
}: {
    requestedMpId: string
    meterListResolved: boolean
    meteringPointIds: ReadonlyArray<string>
    isManagedScope: boolean
    selectedZevId: string
}): { selectedMpId: string; isResolving: boolean; valid: boolean } {
    const isSentinel = requestedMpId === ALL_METERING_POINTS_VALUE
    const valid = isSentinel
        ? isManagedScope && !!selectedZevId
        : !requestedMpId || (meterListResolved && meteringPointIds.includes(requestedMpId))
    return {
        valid,
        selectedMpId: valid ? requestedMpId : '',
        isResolving: !!requestedMpId && !isSentinel && !meterListResolved,
    }
}

/**
 * Chart default without `?metering_point=`: the community total for management
 * readers, a participant's sole meter, else none. Derived; never written to the URL.
 */
export function defaultMeterSelection({
    isManagedScope,
    selectedZevId,
    meterListResolved,
    meteringPointIds,
}: {
    isManagedScope: boolean
    selectedZevId: string
    meterListResolved: boolean
    meteringPointIds: ReadonlyArray<string>
}): { selectedMpId: string; isResolving: boolean } {
    if (isManagedScope) {
        return { selectedMpId: selectedZevId ? ALL_METERING_POINTS_VALUE : '', isResolving: false }
    }
    if (!meterListResolved) return { selectedMpId: '', isResolving: true }
    return { selectedMpId: meteringPointIds.length === 1 ? meteringPointIds[0] : '', isResolving: false }
}

// ── Page ──────────────────────────────────────────────────────────────────────

export function MeteringChartPage({ tab }: { tab: 'chart' | 'quality' | 'imports' }) {
    const { searchParams, updateParams } = usePageNavigation()
    const { t } = useTranslation()
    const scopeNote = useScopeNote()
    const { user, isImpersonating } = useAuth()
    const { settings } = useAppSettings()
    const { selectedZevId, selectedZev, entries, isLoading: scopeLoading, isError: scopeError } = useManagedZev()
    const { isZevScope: isManagedScope, canWriteSelectedCommunity } = useCommunityAccess()
    const interval: BillingInterval = (selectedZev?.billing_interval as BillingInterval) ?? 'monthly'

    // The aligned floor only guards whole-period prev/next nav; custom ranges
    // stay free-form (pre-first-billing windows are legitimate on metering).
    const minPeriod = useMemo(
        () => firstAlignedBillingPeriod(selectedZev?.start_date ?? null, interval),
        [selectedZev?.start_date, interval],
    )
    const { period, setPeriod: handlePeriodChange, isReady: periodReady } = useBillingPeriodParams({
        interval,
        ready: isManagedScope ? !!selectedZev : !!user,
        scopeId: selectedZevId,
        fallback: 'current',
        legacyParams: true,
        scopeChange: 'preserve-url',
    })
    const [bucket, setBucket] = useState<'day' | 'hour' | 'month'>('day')
    const rawHintId = useId()

    // Data queries
    // Operator-only lookup; /zevs/ is 403 for participants.
    const zevsQuery = useQuery({ queryKey: queryKeys.zev.list(), queryFn: fetchZevs, enabled: isManagedScope })
    const mpQuery = useQuery({
        queryKey: queryKeys.metering.points(selectedZevId || undefined),
        queryFn: () => fetchMeteringPoints(selectedZevId || undefined),
        enabled: periodReady && tab !== 'imports',
    })

    const meteringPoints = (mpQuery.data ?? []).filter(
        (meteringPoint) => !isManagedScope || !selectedZevId || meteringPoint.zev === selectedZevId,
    )
    const requestedMpId = searchParams.get('metering_point') ?? ''
    // The sentinel resolves from scope; real IDs resolve against the inventory (URL untouched until then).
    const isSentinelRequested = requestedMpId === ALL_METERING_POINTS_VALUE
    const meterListResolved = mpQuery.data !== undefined
    const meterListPending = mpQuery.isPending || mpQuery.isFetching
    const meteringPointIds = meteringPoints.map(mp => mp.id)
    const { selectedMpId, isResolving: selectionUnresolved, valid: validMpSelection } = resolveMeterSelection({
        requestedMpId,
        meterListResolved,
        meteringPointIds,
        isManagedScope,
        selectedZevId,
    })
    // Without an explicit meter the chart opens on a default (the Data
    // Quality tab keeps "all meters").
    const defaultSelection = defaultMeterSelection({ isManagedScope, selectedZevId, meterListResolved, meteringPointIds })
    const chartMpId = requestedMpId ? selectedMpId : defaultSelection.selectedMpId
    const isResolvingMpSelection = (selectionUnresolved && meterListPending)
        || (!requestedMpId && defaultSelection.isResolving && !mpQuery.isError)
    const hasNoMeters = meterListResolved && meteringPoints.length === 0
    const qualityBlockedOnMeterList = tab === 'quality' && !!requestedMpId && !isSentinelRequested && !meterListResolved
    const isZevTotal = chartMpId === ALL_METERING_POINTS_VALUE
    // The total is requested at once but only shown once the meter list is
    // known, so an empty community never flashes a chart.
    const awaitingMeterList = !!chartMpId && !meterListResolved && !mpQuery.isError
    const showChart = !!chartMpId && !hasNoMeters && !awaitingMeterList
    const showRawHint = tab === 'chart' && isZevTotal && meteringPoints.length > 0
    const chartQuery = useQuery({
        // Distinct cache entry per ZEV, since the "meteringPointId" slot of
        // the key is the same fixed sentinel regardless of which ZEV is
        // being totalled.
        queryKey: queryKeys.metering.chartData(
            isZevTotal ? `zev:${selectedZevId}` : chartMpId,
            period.from,
            period.to,
            bucket,
        ),
        queryFn: () =>
            isZevTotal
                ? fetchChartData({ zevId: selectedZevId, dateFrom: period.from, dateTo: period.to, bucket })
                : fetchChartData({ meteringPoint: chartMpId, dateFrom: period.from, dateTo: period.to, bucket }),
        enabled: periodReady && tab === 'chart' && !hasNoMeters && (isZevTotal ? !!selectedZevId : !!chartMpId),
    })

    // The Data Quality tab has no concept of "whole ZEV total" — it already
    // lists every metering point in the selected ZEV as its own row, which
    // is what the sentinel would mean here anyway. Forwarding it as a
    // metering_point filter would 500 the request (it isn't a UUID, #671),
    // so it's treated the same as "no meter filter" on this tab.
    const qualityMeteringPointFilter = selectedMpId === ALL_METERING_POINTS_VALUE ? undefined : selectedMpId || undefined

    const qualityQuery = useQuery({
        queryKey: queryKeys.metering.qualityStatus(period.from, period.to, isManagedScope ? selectedZevId || undefined : undefined, qualityMeteringPointFilter),
        queryFn: () =>
            fetchMeteringDataQualityStatus({
                dateFrom: period.from,
                dateTo: period.to,
                zevId: selectedZevId && isManagedScope ? selectedZevId : undefined,
                meteringPointId: qualityMeteringPointFilter,
            }),
        // Expensive (one query per visible metering point server-side) and
        // only shown on the Data Quality tab — don't run it just because the
        // Chart tab happened to be open (#638).
        enabled: periodReady && (!requestedMpId || isSentinelRequested || meterListResolved) && tab === 'quality' && (!isManagedScope || !!selectedZevId),
    })

    const zevNameById = new Map((zevsQuery.data ?? []).map((z) => [z.id, z.name]))

    const data: ChartDataPoint[] = chartQuery.data ?? []

    const totalIn = data.reduce((sum, d) => sum + d.in_kwh, 0)
    const totalOut = data.reduce((sum, d) => sum + d.out_kwh, 0)
    const hasOut = data.some((d) => d.out_kwh > 0)
    const averageIn = data.length > 0 ? totalIn / data.length : 0
    const peakIn = peakChartPoint(data, 'in_kwh')

    // Sync the selected metering point to the URL
    const handleMpChange = useCallback((id: string) => {
        updateParams(params => {
            if (id) params.set('metering_point', id)
            else params.delete('metering_point')
        })
    }, [updateParams])

    // Retain query parameters when switching route-based tabs.
    const handleTabChange = (value: string | null) => {
        updateParams(params => params.delete('tab'), {
            pathname: `/metering/${value === 'quality' ? 'quality' : value === 'imports' ? 'imports' : 'chart'}`,
        })
    }

    // Jumping from a Data Quality row to that meter's chart changes both the
    // route and ?metering_point= at once (#648). Keep the remaining filters so
    // the period survives the route-based tab switch.
    const handleJumpToChart = useCallback((meteringPointId: string) => {
        updateParams(params => {
            params.set('metering_point', meteringPointId)
            params.delete('tab')
        }, { pathname: '/metering/chart' })
    }, [updateParams])

    // Data Quality: click a severity card to filter the table to it; click
    // the active one again to clear (#648). Persisted in the URL like the
    // other filters/selectors on this page.
    const severityFilter = readSeverityFilter(searchParams)
    const handleSeverityFilterChange = useCallback((next: DataQualitySeverity | 'all') => {
        updateParams(nextParams => {
            if (next === 'all') {
                nextParams.delete('quality_severity')
            } else {
                nextParams.set('quality_severity', next)
            }
        })
    }, [updateParams])

    const toggleSeverity = useCallback(
        (severity: DataQualitySeverity) =>
            handleSeverityFilterChange(severityFilter === severity ? 'all' : severity),
        [handleSeverityFilterChange, severityFilter],
    )

    // A holder can genuinely be named "Unassigned". Translate only an absent assignment.
    const noAssignment = t('meteringDataQuality.noAssignment')
    const qualityPoints = useMemo(() => (qualityQuery.data?.metering_points ?? []).map(point =>
        point.has_period_assignment === false ? { ...point, participant_name: noAssignment } : point,
    ), [qualityQuery.data, noAssignment])

    const [gapsSelection, setGapsSelection] = useState<{ id: string; context: string } | null>(null)
    const gapsContext = `${tab}:${selectedZevId}:${period.from}:${period.to}:${requestedMpId}:${severityFilter}`
    // Close immediately on a scope/filter change, even before the new query resolves.
    const gapsPoint = gapsSelection?.context === gapsContext
        ? qualityPoints.find(mp => mp.id === gapsSelection.id && mp.gaps.length > 0) ?? null
        : null
    // Drop a selection that no longer resolves, so a later refetch can't reopen it.
    useEffect(() => { if (!gapsPoint) setGapsSelection(null) }, [gapsPoint])

    const handleGoToImports = () => {
        setGapsSelection(null)
        updateParams(params => params.delete('tab'), { pathname: '/metering/imports' })
    }

    const selectedMp = meteringPoints.find((m) => m.id === chartMpId)
    const selectedMpDataRange = meteringPointDataRange(selectedMp)

    useEffect(() => {
        // ScopeGuard cannot stop this parent effect. A cold or failed scope
        // lookup has not established whether the aggregate link is valid.
        const scopeResolved = !isManagedScope || (!scopeLoading && (!scopeError || !!selectedZev))
        const resolvable = isSentinelRequested ? scopeResolved : meterListResolved
        if (requestedMpId && !validMpSelection && resolvable) handleMpChange('')
    }, [requestedMpId, validMpSelection, handleMpChange, meterListResolved, isSentinelRequested, scopeLoading, scopeError, selectedZev, isManagedScope])

    // Data Quality table rows: filtered to the active severity card, with a
    // sortable numeric rank alongside the string severity (#648).
    const qualityRows = useMemo(
        () => filterAndRankQualityRows(qualityPoints, severityFilter),
        [qualityPoints, severityFilter],
    )

    const severityCounts = useMemo(() => {
        const points = qualityQuery.data?.metering_points ?? []
        return {
            green: points.filter((mp) => mp.severity === 'green').length,
            yellow: points.filter((mp) => mp.severity === 'yellow').length,
            red: points.filter((mp) => mp.severity === 'red').length,
        }
    }, [qualityQuery.data])

    const severityOptions = (['green', 'yellow', 'red'] as const).filter(severity =>
        severityCounts[severity] > 0 || severityFilter === severity,
    )

    const qualityColumns = useMemo<ColumnDef<(typeof qualityRows)[number], unknown>[]>(() => [
        {
            accessorKey: 'meter_id',
            header: t('meteringDataQuality.meterId'),
            cell: (ctx) => (
                <button
                    type="button"
                    className="table-inline-link"
                    onClick={() => handleJumpToChart(ctx.row.original.id)}
                >
                    {ctx.row.original.meter_id}
                </button>
            ),
        },
        {
            accessorKey: 'participant_name',
            header: t('meteringDataQuality.participant'),
        },
        {
            accessorKey: 'data_completeness',
            header: t('meteringDataQuality.dataCompleteness'),
            meta: { numeric: true },
            cell: (ctx) => {
                const mp = ctx.row.original
                return (
                    <div className="actions-row">
                        <div style={{ width: '80px', flexShrink: 0, height: '20px', background: 'var(--line-subtle)', borderRadius: '4px', overflow: 'hidden' }}>
                            <div
                                style={{
                                    height: '100%',
                                    background: mp.severity === 'green' ? DIVERGING_POSITIVE : mp.severity === 'yellow' ? CHART_LOCAL : NEGATIVE_COLOR,
                                    width: `${mp.data_completeness}%`,
                                }}
                            />
                        </div>
                        <strong className="metering-dq-percent">{formatPercent(mp.data_completeness, { maxDecimals: 0 })}</strong>
                    </div>
                )
            },
        },
        {
            accessorKey: 'severityRank',
            sortDescFirst: false,
            header: t('meteringDataQuality.status'),
            cell: (ctx) => {
                const mp = ctx.row.original
                const issue = (label: string) => canWriteSelectedCommunity
                    ? <Link
                        className="table-inline-link"
                        to={`/metering/points?search=${encodeURIComponent(mp.meter_id)}`}
                        aria-label={`${label} (${mp.meter_id})`}
                    >{label}</Link>
                    : label
                return (
                    <>
                        {t(SEVERITY_LABELS[mp.severity].label)}
                        {mp.assignment_overlap && (
                            <div className="metering-dq-warning">
                                {issue(t(canWriteSelectedCommunity ? 'meteringDataQuality.assignmentOverlapWarning' : 'meteringDataQuality.assignmentOverlapViewer'))}
                            </div>
                        )}
                        {mp.unassigned_readings > 0 && (
                            <div className="metering-dq-warning">
                                {issue(t('meteringDataQuality.unassignedWarning', { readings: mp.unassigned_readings, days: mp.unassigned_days }))}
                            </div>
                        )}
                    </>
                )
            },
        },
        {
            id: 'gaps',
            accessorFn: totalGapDays,
            header: t('meteringDataQuality.gaps'),
            cell: (ctx) => {
                const mp = ctx.row.original
                if (mp.gaps.length === 0) {
                    return (
                        <span className="metering-dq-complete muted">
                            <span aria-hidden="true">—</span>
                            <span className="visually-hidden">{t('meteringDataQuality.noGaps')}</span>
                        </span>
                    )
                }
                const days = meteringGapDays(t, mp.total_days - mp.days_with_data, mp.partial_days)
                return (
                    <button
                        type="button"
                        className="table-inline-link"
                        aria-haspopup="dialog"
                        aria-label={t('meteringDataQuality.showGapsFor', { days, meter: mp.meter_id })}
                        onClick={() => setGapsSelection({ id: mp.id, context: gapsContext })}
                    >
                        {days}
                    </button>
                )
            },
        },
    ], [t, canWriteSelectedCommunity, gapsContext, handleJumpToChart, setGapsSelection])

    return (
        <div className="page-stack">
            <PageHeader
                eyebrow={selectedCommunityName({ selectedZev, entries, selectedZevId })}
                communitySwitch
                scopeNote={scopeNote}
                title={t('pages.meteringData.title')}
                description={t('pages.meteringData.description')}
            />

            <ScopeGuard skeleton="table">
            <AppTabs
                value={tab}
                keepMounted={false}
                onChange={handleTabChange}
            >
                <AppTabs.List aria-label={t('pages.meteringData.title')}>
                    <AppTabs.Tab value="chart">{t('nav.meteringCharts')}</AppTabs.Tab>
                    {isManagedScope && <AppTabs.Tab value="quality">{t('nav.meteringDataQuality')}</AppTabs.Tab>}
                    {isManagedScope && <AppTabs.Tab value="imports">{t('nav.meteringImportsTab')}</AppTabs.Tab>}
                </AppTabs.List>

                {tab !== 'imports' && <div className="filter-bar">
                    {mpQuery.isError && (
                        <Notice tone={meterListResolved ? 'warning' : 'error'} onRetry={() => void mpQuery.refetch()} isRetrying={mpQuery.isFetching}>
                            {formatApiError(mpQuery.error)}
                        </Notice>
                    )}
                    <PeriodSelector
                        interval={interval}
                        from={period.from}
                        to={period.to}
                        minFrom={minPeriod?.from}
                        onChange={handlePeriodChange}
                    />

                    {tab === 'chart' && (
                        <div className="filter-bar-fields">
                            {!isManagedScope && meteringPoints.length === 1 && selectedMp ? (
                                <dl className="filter-bar-value">
                                    <dt className="muted">{t('pages.meteringPoints.columns.meter')}</dt>
                                    <dd>{meteringPointOptionLabel(selectedMp, undefined, t)}</dd>
                                </dl>
                            ) : !hasNoMeters && (
                                <label>
                                    <span>{t('pages.meteringData.meteringPoint')}</span>
                                    <select
                                        value={chartMpId}
                                        aria-describedby={showRawHint ? rawHintId : undefined}
                                        onChange={(e) => handleMpChange(e.target.value)}
                                    >
                                        {!chartMpId && <option value="">{t('pages.meteringData.selectMeteringPoint')}</option>}
                                        {isManagedScope && selectedZevId && (
                                            <option value={ALL_METERING_POINTS_VALUE}>
                                                {t('pages.meteringData.wholeZevTotal')}
                                            </option>
                                        )}
                                        {meteringPoints.map((mp) => (
                                            <option key={mp.id} value={mp.id}>
                                                {meteringPointOptionLabel(mp, zevNameById.get(mp.zev), t)}
                                            </option>
                                        ))}
                                    </select>
                                </label>
                            )}

                            <label>
                                <span>{t('pages.meteringData.resolution')}</span>
                                <select
                                    value={bucket}
                                    onChange={(e) => setBucket(e.target.value as 'day' | 'hour' | 'month')}
                                >
                                    <option value="hour">{t('pages.meteringData.resolutions.hour')}</option>
                                    <option value="day">{t('pages.meteringData.resolutions.day')}</option>
                                    <option value="month">{t('pages.meteringData.resolutions.month')}</option>
                                </select>
                            </label>
                        </div>
                    )}
                    {/* Below the row, so the fields keep one baseline. */}
                    {showRawHint && (
                        <p id={rawHintId} className="muted filter-bar-note">
                            {t('pages.meteringData.rawTable.unavailableForZevTotal')}
                        </p>
                    )}

                    {tab === 'quality' && (
                        <div className="filter-bar-fields">
                            <label>
                                <span>{t('pages.meteringData.meterIdOptional')}</span>
                                <select
                                    // The "whole ZEV total" sentinel has no matching option here
                                    // (this tab already lists every meter as its own row) — show
                                    // it as the "all metering points" option instead of a value
                                    // React can't match to anything (#671).
                                    value={selectedMpId === ALL_METERING_POINTS_VALUE ? '' : selectedMpId}
                                    onChange={(e) => handleMpChange(e.target.value)}
                                >
                                    <option value="">{t('pages.meteringData.allMeteringPoints')}</option>
                                    {meteringPoints.map((mp) => (
                                        <option key={mp.id} value={mp.id}>
                                            {meteringPointOptionLabel(mp, zevNameById.get(mp.zev), t)}
                                        </option>
                                    ))}
                                </select>
                            </label>
                        </div>
                    )}
                </div>}

                <AppTabs.Panel value="chart">
                    <div className="page-stack">
                        {isResolvingMpSelection || awaitingMeterList ? (
                            <PageSkeleton variant="card" />
                        ) : hasNoMeters ? (
                            isManagedScope ? (
                                <EmptyState
                                    titleKey="pages.meteringData.noMetersTitle"
                                    actions={[{ labelKey: 'nav.meteringPoints', to: '/metering/points' }]}
                                />
                            ) : (
                                <EmptyState
                                    titleKey="pages.meteringData.noOwnMetersTitle"
                                    descriptionKey="pages.meteringData.noOwnMeters"
                                />
                            )
                        ) : !chartMpId && !requestedMpId && meterListResolved ? (
                            <EmptyState
                                titleKey="pages.meteringData.noPointSelectedTitle"
                                descriptionKey="pages.meteringData.noPointSelected"
                            />
                        ) : null}

                        {showChart && chartQuery.isLoading && <PageSkeleton variant="card" />}
                        {showChart && chartQuery.isError && (
                            <Notice tone="error" onRetry={() => void chartQuery.refetch()} isRetrying={chartQuery.isFetching}>{formatApiError(chartQuery.error)}</Notice>
                        )}

                        {showChart && chartQuery.data && (
                            <>
                                <div className="stat-grid metering-stats">
                                    <StatCard
                                        label={t('pages.meteringData.stats.totalConsumption')}
                                        value={formatKwh(totalIn, { maxDecimals: 2 })}
                                        unit="kWh"
                                    />
                                    {peakIn && (
                                        <>
                                            <StatCard
                                                label={t(`pages.meteringData.stats.averageConsumption.${bucket}`)}
                                                value={formatKwh(averageIn, { maxDecimals: 2 })}
                                                unit="kWh"
                                            />
                                            <StatCard
                                                label={t(`pages.meteringData.stats.peakConsumption.${bucket}`)}
                                                value={formatKwh(peakIn.in_kwh, { maxDecimals: 2 })}
                                                unit="kWh"
                                                hint={formatMeteringBucketDetail(peakIn.bucket, bucket, settings)}
                                            />
                                        </>
                                    )}
                                    {hasOut && (
                                        <StatCard
                                            label={t(outReadingLabelKey(selectedMp?.meter_type, 'pages.meteringData.stats.totalProduction', 'pages.meteringData.stats.totalFeedIn'))}
                                            value={formatKwh(totalOut, { maxDecimals: 2 })}
                                            unit="kWh"
                                        />
                                    )}
                                    <StatCard
                                        label={t(BUCKET_COUNT_LABEL_KEY[bucket])}
                                        value={data.length}
                                    />
                                </div>

                                {data.length === 0 ? (
                                    <EmptyState
                                        titleKey="pages.meteringData.noReadingsTitle"
                                        descriptionKey={selectedMpDataRange ? 'pages.meteringData.noReadingsWithRange' : undefined}
                                        descriptionOptions={selectedMpDataRange ? {
                                            from: formatShortDate(selectedMpDataRange.from, settings),
                                            to: formatShortDate(selectedMpDataRange.to, settings),
                                        } : undefined}
                                        actions={selectedMpDataRange ? [{
                                            labelKey: 'pages.meteringData.jumpToAvailableData',
                                            onClick: () => handlePeriodChange(selectedMpDataRange),
                                        }] : undefined}
                                    />
                                ) : (
                                    <MeteringChart
                                        key={JSON.stringify([selectedZevId, chartMpId, period.from, period.to, bucket, data.length])}
                                        data={data}
                                        bucket={bucket}
                                        hasOut={hasOut}
                                        meterType={selectedMp?.meter_type}
                                        settings={settings}
                                    />
                                )}

                                {!isZevTotal && (
                                    <RawMeteringTable
                                        meteringPointId={chartMpId}
                                        dateFrom={period.from}
                                        dateTo={period.to}
                                        hasOut={hasOut}
                                        meterType={selectedMp?.meter_type}
                                        meterId={selectedMp?.meter_id}
                                        canReadAssignments={isManagedScope}
                                        canReadHeld={isManagedScope}
                                    />
                                )}
                            </>
                        )}
                    </div>
                </AppTabs.Panel>

                <AppTabs.Panel value="quality">
                    <MeteringGapsModal
                        point={gapsPoint}
                        period={period}
                        onClose={() => setGapsSelection(null)}
                        onGoToImports={handleGoToImports}
                    />
                    <div className="page-stack">
                        {tab === 'quality' && canWriteSelectedCommunity && selectedZevId && !!meteringPoints.length && (
                            <ServiceWindows key={`${user?.id}:${gapsContext}`} account={user?.id}
                                zev={selectedZevId} points={meteringPoints} from={period.from} to={period.to} />
                        )}
                        {qualityBlockedOnMeterList ? (
                            meterListPending ? <PageSkeleton variant="table" /> : null
                        ) : (
                        <>
                        {qualityQuery.isLoading && <PageSkeleton variant="table" />}
                        {qualityQuery.isError && (
                            <Notice tone="error" onRetry={() => void qualityQuery.refetch()} isRetrying={qualityQuery.isFetching}>{formatApiError(qualityQuery.error)}</Notice>
                        )}
                        {qualityQuery.data && (
                            <>
                                {qualityQuery.data.metering_points.length === 0 ? (
                                    <EmptyState
                                        titleKey="meteringDataQuality.noData"
                                        actions={severityFilter === 'all'
                                            ? [{ labelKey: 'nav.meteringPoints', to: '/metering/points' }]
                                            : [{ labelKey: 'common.clearFilter', onClick: () => handleSeverityFilterChange('all') }]}
                                    />
                                ) : (
                                    <>
                                        {/* Keep a bookmarked filter clearable even if no points still match it. */}
                                        {(severityOptions.length > 1 || severityFilter !== 'all') && (
                                            <div className="stat-grid">
                                                {severityOptions.map(severity => {
                                                    const { label, hint, tone } = SEVERITY_LABELS[severity]
                                                    return (
                                                        <StatCard
                                                            key={severity}
                                                            label={t(label)}
                                                            hint={t(hint)}
                                                            value={severityCounts[severity]}
                                                            tone={tone}
                                                            onPress={() => toggleSeverity(severity)}
                                                            pressed={severityFilter === severity}
                                                        />
                                                    )
                                                })}
                                            </div>
                                        )}

                                        <div className="table-card">
                                            <DataTable
                                                data={qualityRows}
                                                columns={qualityColumns}
                                                getRowId={(row) => row.id}
                                                emptyMessage={t('meteringDataQuality.noneMatchFilter')}
                                            />
                                        </div>
                                    </>
                                )}
                            </>
                        )}
                        </>
                        )}
                        {tab === 'quality' && selectedZev && !selectedZev.disabled_at && !isImpersonating &&
                            user?.memberships?.some(m => m.zev === selectedZevId && m.access === 'manager') && (
                            <MeteringAlertPreference key={`${user.id}:${selectedZevId}`} userId={user.id} zev={selectedZevId} />
                        )}
                    </div>
                </AppTabs.Panel>

                {/* Import history owns its wizard, queries and guards. */}
                {isManagedScope && (
                    <AppTabs.Panel value="imports">
                        <ImportsContent />
                    </AppTabs.Panel>
                )}
            </AppTabs>
            </ScopeGuard>
        </div>
    )
}
