import { faDownload } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fetchAnnualReport } from '../../lib/api/invoices'
import { queryKeys } from '../../lib/api/queryKeys'
import { useCommunityAccess } from '../../lib/communityAccess'
import { AXIS_COLOR, CHART_CONSUMPTION, CHART_GRIDLINE, CHART_LOCAL } from '../../lib/chartTokens'
import { CHART_AXIS_TICK, CHART_TOOLTIP_STYLE } from '../../lib/chartTheme'
import { formatMonthName } from '../../lib/dates'
import { formatChfAmount, formatKwh, formatPercent, formatPercentFigure } from '../../lib/numbers'
import { behindMeterHintKey, grossRate } from '../../lib/supplementary'
import { EmptyState } from '../../components/EmptyState'
import { IconActionButton } from '../../components/IconActionButton'
import { Notice } from '../../components/Notice'
import { StatCard } from '../../components/StatCard'
import { PageSkeleton } from '../../components/PageSkeleton'
import { BehindMeterBadge } from '../../components/BehindMeterBadge'
import { NetMeteredRate, OwnSystemLegend } from '../../components/dashboard/NetMeteredRate'
import { SortableHeader, useTableSorting } from '../../components/tableSorting'
import type { AnnualReport, AnnualReportBalance } from '../../types/api'
import { downloadMonthlyEnergy, downloadParticipantSavings, downloadProducerUplift, participantSelfSufficiency } from './annualReport'

const percentOrDash = (value: number | null | undefined) => (value == null ? '—' : formatPercent(value))
// A year's energy reads in whole kWh; decimals are noise at this scale.
const yearKwh = (value: number) => `${formatKwh(value, { maxDecimals: 0 })} kWh`
const chfOrDash = (value: string | null | undefined) => (value == null ? '—' : formatChfAmount(Number(value)))

type AnnualReportSectionProps = {
    zevId: string
    year: number
}

/**
 * The annual ZEV report (spec 2026-09-annual-zev-report §7): the year's
 * balance and rates, their monthly trend against the previous year, and what
 * participation saved each participant according to their invoices.
 */
export function AnnualReportSection({ zevId, year }: AnnualReportSectionProps) {
    const { t } = useTranslation()
    const { canWriteSelectedCommunity } = useCommunityAccess()
    const reportQuery = useQuery({
        queryKey: queryKeys.invoices.annualReport(zevId, year),
        queryFn: () => fetchAnnualReport({ zev_id: zevId, year }),
    })

    if (reportQuery.isPending) return <PageSkeleton variant="cardList" />
    if (reportQuery.isError && !reportQuery.data) {
        return (
            <Notice tone="error" onRetry={() => void reportQuery.refetch()} isRetrying={reportQuery.isFetching}>
                {t('pages.reports.annualReport.error')}
            </Notice>
        )
    }

    const report = reportQuery.data
    const cardProps = { report, canDownload: reportQuery.isSuccess && reportQuery.fetchStatus === 'idle' }
    return (
        <>
            {reportQuery.isError && (
                <Notice tone="warning" onRetry={() => void reportQuery.refetch()} isRetrying={reportQuery.isFetching}>
                    {t('common.refreshError')}
                </Notice>
            )}
            {report.excluded_cross_year_invoices > 0 && (
                <Notice tone="warning">
                    {t('pages.reports.annualReport.crossYear', { count: report.excluded_cross_year_invoices })}{' '}
                    <a href="#billed-electricity-costs">{t('pages.reports.annualReport.reviewWorkbook')}</a>{' '}
                    {t('pages.reports.annualReport.workbookPeriod')}
                </Notice>
            )}
            {report.has_data ? (
                <>
                    <AnnualReportKpis report={report} />
                    <AnnualTrendCard {...cardProps} />
                    <ParticipantSavingsCard {...cardProps} canImport={canWriteSelectedCommunity} />
                    <ProducerUpliftCard {...cardProps} />
                </>
            ) : (
                <EmptyState
                    titleKey="pages.reports.annualReport.noData"
                    titleOptions={{ year }}
                    descriptionKey="pages.reports.annualReport.noDataHint"
                    actions={canWriteSelectedCommunity ? [
                        { labelKey: 'pages.reports.annualReport.importAction', variant: 'primary', to: '/metering/imports' },
                    ] : undefined}
                />
            )}
        </>
    )
}

function previousHint(
    t: ReturnType<typeof useTranslation>['t'],
    previous: AnnualReportBalance | null,
    key: 'self_consumption_rate' | 'self_sufficiency_rate',
    year: number,
) {
    const value = previous?.[key]
    return value == null ? undefined : t('pages.reports.annualReport.hints.previousYear', { rate: formatPercent(value), year: year - 1 })
}

function AnnualReportKpis({ report }: { report: AnnualReport }) {
    const { t } = useTranslation()
    const { totals, previous_totals: previous, year } = report
    return (
        <>
            <section className="kpi-row" aria-label={t('pages.reports.annualReport.title', { year })}>
                <StatCard
                    accent
                    label={t('pages.reports.annualReport.stats.selfConsumptionRate')}
                    value={totals.self_consumption_rate == null ? null : formatPercentFigure(totals.self_consumption_rate)}
                    unit="%"
                    hint={previousHint(t, previous, 'self_consumption_rate', year)}
                />
                <StatCard
                    label={t('pages.reports.annualReport.stats.selfSufficiencyRate')}
                    value={totals.self_sufficiency_rate == null ? null : formatPercentFigure(totals.self_sufficiency_rate)}
                    unit="%"
                    hint={previousHint(t, previous, 'self_sufficiency_rate', year)}
                />
                <StatCard label={t('pages.reports.annualReport.stats.produced')} value={formatKwh(totals.produced_kwh, { maxDecimals: 0 })} unit="kWh" />
                <StatCard label={t('pages.reports.annualReport.stats.consumed')} value={formatKwh(totals.consumed_kwh, { maxDecimals: 0 })} unit="kWh" />
                <StatCard
                    label={t('pages.reports.annualReport.stats.savings')}
                    value={report.savings_total_chf == null ? null : formatChfAmount(Number(report.savings_total_chf))}
                    currency="CHF"
                    hint={t('pages.reports.annualReport.hints.savings')}
                />
                {report.uplift_total_chf !== null && (
                    <StatCard
                        label={t('pages.reports.annualReport.stats.uplift')}
                        value={formatChfAmount(Number(report.uplift_total_chf))}
                        currency="CHF"
                        hint={t('pages.reports.annualReport.hints.uplift')}
                    />
                )}
            </section>
            {report.has_behind_meter_generation && <p className="muted">{t('behindMeter.zevNote')}</p>}
        </>
    )
}

type ReportCardProps = { report: AnnualReport; canDownload: boolean }

function ReportCardHeader({ section, onDownload }: {
    section: 'trend' | 'participants' | 'uplift'
    onDownload?: () => void
}) {
    const { t } = useTranslation()
    return (
        <div className="card-header">
            <h3 className="flex-1">{t(`pages.reports.annualReport.${section}.title`)}</h3>
            {onDownload && (
                <IconActionButton label={t(`pages.reports.annualReport.downloadCsv.${section}`)} onClick={onDownload}>
                    <FontAwesomeIcon icon={faDownload} fixedWidth />
                </IconActionButton>
            )}
        </div>
    )
}

function AnnualTrendCard({ report, canDownload }: ReportCardProps) {
    const { t } = useTranslation()
    const hasPrevious = report.previous_totals !== null
    const data = report.months.map((m) => ({
        ...m,
        label: formatMonthName(new Date(Date.UTC(2000, m.month - 1, 15)), { month: 'short', timeZone: 'UTC' }),
    }))

    const current = String(report.year)
    const previous = String(report.year - 1)
    return (
        <section className="card">
            <ReportCardHeader section="trend" onDownload={canDownload ? () => downloadMonthlyEnergy(report) : undefined} />
            <p className="muted">{t('pages.reports.annualReport.trend.description')}</p>
            <ResponsiveContainer width="100%" height={300}>
                <LineChart data={data} margin={{ top: 4, right: 16, bottom: 4, left: 0 }}>
                    <CartesianGrid stroke={CHART_GRIDLINE} strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="label" tick={CHART_AXIS_TICK} stroke={AXIS_COLOR} />
                    <YAxis tick={CHART_AXIS_TICK} stroke={AXIS_COLOR} unit="%" width={44} domain={[0, 100]} />
                    <Tooltip
                        contentStyle={CHART_TOOLTIP_STYLE}
                        formatter={(value) => (typeof value === 'number' ? formatPercent(value) : '—')}
                    />
                    <Legend />
                    <Line
                        type="monotone"
                        dataKey="self_consumption_rate"
                        name={t('pages.reports.annualReport.trend.selfConsumption', { year: current })}
                        stroke={CHART_LOCAL}
                        strokeWidth={2}
                    />
                    <Line
                        type="monotone"
                        dataKey="self_sufficiency_rate"
                        name={t('pages.reports.annualReport.trend.selfSufficiency', { year: current })}
                        stroke={CHART_CONSUMPTION}
                        strokeWidth={2}
                    />
                    {hasPrevious && (
                        <Line
                            type="monotone"
                            dataKey="previous_self_consumption_rate"
                            name={t('pages.reports.annualReport.trend.selfConsumption', { year: previous })}
                            stroke={CHART_LOCAL}
                            strokeDasharray="5 4"
                            strokeOpacity={0.6}
                            dot={false}
                        />
                    )}
                    {hasPrevious && (
                        <Line
                            type="monotone"
                            dataKey="previous_self_sufficiency_rate"
                            name={t('pages.reports.annualReport.trend.selfSufficiency', { year: previous })}
                            stroke={CHART_CONSUMPTION}
                            strokeDasharray="5 4"
                            strokeOpacity={0.6}
                            dot={false}
                        />
                    )}
                </LineChart>
            </ResponsiveContainer>
        </section>
    )
}

function ParticipantSavingsCard({ report, canDownload, canImport }: ReportCardProps & { canImport: boolean }) {
    const { t } = useTranslation()
    const savingsSort = useTableSorting(report.participants, {
        participant: row => row.participant_name,
        consumption: row => row.consumed_kwh,
        fromZev: row => row.from_zev_kwh,
        selfSufficiency: participantSelfSufficiency,
        localCost: row => row.savings ? Number(row.savings.local_chf) : null,
        gridCost: row => row.savings ? Number(row.savings.hypothetical_chf) : null,
        savings: row => row.savings ? Number(row.savings.saved_chf) : null,
    })
    return (
        <section className="card">
            <ReportCardHeader
                section="participants"
                onDownload={canDownload && savingsSort.rows.length > 0
                    ? () => downloadParticipantSavings(report, savingsSort.rows)
                    : undefined}
            />
            <p className="muted">{t('pages.reports.annualReport.participants.description')}</p>
            {report.participants.length === 0 ? (
                <EmptyState
                    titleKey="pages.reports.annualReport.participants.emptyTitle"
                    descriptionKey={canImport ? undefined : 'pages.reports.annualReport.participants.emptyDescription'}
                    actions={canImport ? [
                        { labelKey: 'pages.reports.annualReport.importAction', variant: 'secondary', to: '/metering/imports' },
                    ] : undefined}
                />
            ) : (
                <div className="table-scroll">
                    <table className="participant-table participant-table--static">
                        <thead>
                            <tr>
                                <SortableHeader {...savingsSort.header('participant')}>{t('pages.reports.annualReport.col.participant')}</SortableHeader>
                                <SortableHeader {...savingsSort.header('consumption')} className="numeric">{t('pages.reports.annualReport.col.consumption')}</SortableHeader>
                                <SortableHeader {...savingsSort.header('fromZev')} className="numeric">{t('pages.reports.annualReport.col.fromZev')}</SortableHeader>
                                <SortableHeader {...savingsSort.header('selfSufficiency')} className="numeric">{t('pages.reports.annualReport.col.selfSufficiency')}</SortableHeader>
                                <SortableHeader {...savingsSort.header('localCost')} className="numeric">{t('pages.reports.annualReport.col.localCost')}</SortableHeader>
                                <SortableHeader {...savingsSort.header('gridCost')} className="numeric">{t('pages.reports.annualReport.col.gridCost')}</SortableHeader>
                                <SortableHeader {...savingsSort.header('savings')} className="numeric">{t('pages.reports.annualReport.col.savings')}</SortableHeader>
                            </tr>
                        </thead>
                        <tbody>
                            {savingsSort.rows.map((row) => (
                                <tr key={row.participant_id}>
                                    <td>
                                        {row.participant_name || '-'}
                                        {row.has_behind_meter_generation && (
                                            <BehindMeterBadge hintKey={behindMeterHintKey('participant', row.gross_energy)} />
                                        )}
                                    </td>
                                    <td className="numeric">{yearKwh(row.consumed_kwh)}</td>
                                    <td className="numeric">{yearKwh(row.from_zev_kwh)}</td>
                                    <td className="numeric">
                                        {row.has_behind_meter_generation ? (
                                            <NetMeteredRate gross={row.gross_energy} />
                                        ) : (
                                            percentOrDash(row.self_sufficiency_rate)
                                        )}
                                    </td>
                                    <td className="numeric">{chfOrDash(row.savings?.local_chf)}</td>
                                    <td className="numeric">{chfOrDash(row.savings?.hypothetical_chf)}</td>
                                    <td className="numeric">{chfOrDash(row.savings?.saved_chf)}</td>
                                </tr>
                            ))}
                        </tbody>
                        {report.savings_total_chf !== null && (
                            <tfoot>
                                <tr>
                                    <td>{t('pages.reports.annualReport.participants.total')}</td>
                                    <td colSpan={5} />
                                    <td className="numeric">{chfOrDash(report.savings_total_chf)}</td>
                                </tr>
                            </tfoot>
                        )}
                    </table>
                </div>
            )}
            {report.participants.some(row => row.has_behind_meter_generation && grossRate(row.gross_energy) !== null) && <OwnSystemLegend />}
            <p className="muted m-0">
                {t('pages.reports.annualReport.participants.note')}
            </p>
        </section>
    )
}

/**
 * Producers only: what selling inside the ZEV earned over the feed-in tariff
 * (spec 2026-09-annual-zev-report). A producer whose comparison is unknown
 * keeps a row of dashes, so a missing figure is never mistaken for zero.
 */
function ProducerUpliftCard({ report, canDownload }: ReportCardProps) {
    const { t } = useTranslation()
    const producers = report.participants.filter((row) => row.uplift !== null || row.produced_kwh > 0)
    const upliftSort = useTableSorting(producers, {
        participant: row => row.participant_name,
        sold: row => row.uplift ? Number(row.uplift.local_sold_kwh) : null,
        zevRevenue: row => row.uplift ? Number(row.uplift.local_chf) : null,
        feedInRevenue: row => row.uplift ? Number(row.uplift.feed_in_chf) : null,
        uplift: row => row.uplift ? Number(row.uplift.uplift_chf) : null,
    })
    if (producers.length === 0) return null
    return (
        <section className="card">
            <ReportCardHeader
                section="uplift"
                onDownload={canDownload ? () => downloadProducerUplift(report, upliftSort.rows) : undefined}
            />
            <p className="muted">{t('pages.reports.annualReport.uplift.description')}</p>
            <div className="table-scroll">
                <table className="participant-table participant-table--static">
                    <thead>
                        <tr>
                            <SortableHeader {...upliftSort.header('participant')}>{t('pages.reports.annualReport.col.participant')}</SortableHeader>
                            <SortableHeader {...upliftSort.header('sold')} className="numeric">{t('pages.reports.annualReport.col.sold')}</SortableHeader>
                            <SortableHeader {...upliftSort.header('zevRevenue')} className="numeric">{t('pages.reports.annualReport.col.zevRevenue')}</SortableHeader>
                            <SortableHeader {...upliftSort.header('feedInRevenue')} className="numeric">{t('pages.reports.annualReport.col.feedInRevenue')}</SortableHeader>
                            <SortableHeader {...upliftSort.header('uplift')} className="numeric">{t('pages.reports.annualReport.col.uplift')}</SortableHeader>
                        </tr>
                    </thead>
                    <tbody>
                        {upliftSort.rows.map((row) => (
                            <tr key={row.participant_id}>
                                <td>{row.participant_name || '-'}</td>
                                <td className="numeric">{row.uplift ? yearKwh(Number(row.uplift.local_sold_kwh)) : '—'}</td>
                                <td className="numeric">{chfOrDash(row.uplift?.local_chf)}</td>
                                <td className="numeric">{chfOrDash(row.uplift?.feed_in_chf)}</td>
                                <td className="numeric">{chfOrDash(row.uplift?.uplift_chf)}</td>
                            </tr>
                        ))}
                    </tbody>
                    {report.uplift_total_chf !== null && (
                        <tfoot>
                            <tr>
                                <td>{t('pages.reports.annualReport.uplift.total')}</td>
                                <td colSpan={3} />
                                <td className="numeric">{chfOrDash(report.uplift_total_chf)}</td>
                            </tr>
                        </tfoot>
                    )}
                </table>
            </div>
            <p className="muted" style={{ marginBottom: 0, fontSize: '0.875rem' }}>
                {t('pages.reports.annualReport.uplift.note')}
            </p>
        </section>
    )
}
