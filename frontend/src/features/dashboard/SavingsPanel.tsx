import axios from 'axios'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { ChoiceFilter } from '../../components/ChoiceFilter'
import { Disclosure } from '../../components/Disclosure'
import { EmptyState } from '../../components/EmptyState'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { StatCard } from '../../components/StatCard'
import { fetchSavings } from '../../lib/api/metering'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { daysInPeriod, formatMonthYear } from '../../lib/dates'
import { formatChfAmount, formatKwh, formatPercent } from '../../lib/numbers'
import type { BillingRange } from '../../lib/useBillingPeriodParams'
import type { SavingsMonth, SavingsParams, SavingsScenario, SavingsScenarios } from '../../types/api'
import type { SavingsScope } from './dashboardShared'

export function SavingsPanel({ userId, zevId, participants, period }: SavingsScope & { period: BillingRange }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const [participant, setParticipant] = useState(participants[0].id)
    const [price, setPrice] = useState('')
    const [extra, setExtra] = useState('10')
    const [submitted, setSubmitted] = useState<SavingsParams | null>(null)
    const tooLong = daysInPeriod(period.from, period.to) > 366
    if (submitted && (submitted.date_from !== period.from || submitted.date_to !== period.to)) {
        setSubmitted(null)
    }

    return (
        <>
            <section className="card page-stack">
                {tooLong && <Notice tone="warning">{t('savings.limit')}</Notice>}
                <form onChange={() => setSubmitted(null)} onSubmit={event => {
                    event.preventDefault()
                    if (!tooLong) setSubmitted({
                        zev_id: zevId, participant_id: participant, date_from: period.from, date_to: period.to,
                        grid_chf_per_kwh: price, extra_local_pct: Number(extra),
                    })
                }}>
                    {participants.length > 1 && (
                        <label>
                            <span>{t('pages.dashboard.participant')}</span>
                            <select value={participant} onChange={e => setParticipant(e.target.value)}>
                                {participants.map((row, i) => (
                                    <option key={row.id} value={row.id}>
                                        {t('savings.participation', { index: i + 1, date: formatShortDate(row.valid_from, settings) })}
                                    </option>
                                ))}
                            </select>
                        </label>
                    )}
                    <div className="form-grid form-grid--fit">
                        <label>
                            <span>{t('savings.price')}</span>
                            <input name="grid_chf_per_kwh" type="number" required min="0" max="99.99999" step="0.00001" inputMode="decimal"
                                value={price} onChange={e => setPrice(e.target.value)} />
                            <small className="muted">{t('savings.priceHint')}</small>
                        </label>
                        <label>
                            <span>{t('savings.share')}</span>
                            <input name="extra_local_pct" type="number" required min="0" max="100" step="1"
                                value={extra} onChange={e => setExtra(e.target.value)} />
                            <small className="muted">{t('savings.shareHint')}</small>
                        </label>
                    </div>
                    <button type="submit" className="button button-primary" disabled={tooLong || !!submitted}>{t('savings.calculate')}</button>
                </form>
                <p className="muted form-section-note">{t('savings.assumptions')}</p>
            </section>
            {submitted && <SavingsResults userId={userId} params={submitted} />}
        </>
    )
}

const unavailableTitles = {
    no_readings: 'savings.noReadings',
    tariff: 'savings.tariff',
    allocation: 'savings.allocation',
} as const

function SavingsResults({ userId, params }: { userId: number; params: SavingsParams }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const query = useQuery({
        queryKey: queryKeys.metering.savings(userId, params),
        queryFn: ({ signal }) => fetchSavings(params, signal),
        retry: false,
        gcTime: 0,
        staleTime: Infinity,
    })
    const status = axios.isAxiosError(query.error) ? query.error.response?.status : undefined
    if (status === 401 || status === 403 || status === 404) {
        return <Notice tone="error">{t('savings.denied')}</Notice>
    }
    if (query.isError) return (
        <Notice tone="error" onRetry={() => void query.refetch()} isRetrying={query.isFetching}>
            {t('savings.failed')}
        </Notice>
    )
    const result = query.data
    if (!result) return <PageSkeleton variant="table" />
    if (result.unavailable) return (
        <EmptyState titleKey={unavailableTitles[result.unavailable]}
            descriptionKey={result.missing_month ? 'savings.missingMonth' : undefined}
            descriptionOptions={result.missing_month ? { month: monthLabel(result.missing_month) } : undefined} />
    )

    const { totals, months, solar, behind_meter: hasSolar } = result
    const saved = totals.without_zev.delta_chf
    const minimum = formatPercent(result.minimum_pct)
    const low = months.some(m => m.solar?.reason === 'low_coverage')
    const warnings = [
        months.some(m => !m.scenarios) && t('savings.partial'),
        !totals.more_local && t('savings.missingLocal'),
        hasSolar && !solar && (low ? t('savings.low', { minimum }) : t('savings.netOnly')),
    ].filter(Boolean)
    const extra = params.extra_local_pct
    return (
        <>
            <section className="stat-grid stat-grid--wide" aria-live="polite">
                <StatCard accent label={t(saved < 0 ? 'savings.extraCost' : 'savings.saved')} currency="CHF"
                    value={formatChfAmount(Math.abs(saved))} />
                {hasSolar && (
                    <StatCard label={t('savings.pvSaved')} currency="CHF"
                        value={solar ? formatChfAmount(solar.value_chf) : null}
                        hint={solar ? t('savings.measured', {
                            kwh: kwh(solar.self_kwh), from: formatShortDate(solar.start, settings), to: formatShortDate(solar.end, settings),
                        }) : undefined} />
                )}
            </section>
            <section className="card page-stack savings-comparison">
                <h3>{t('savings.comparison')}</h3>
                <p className="form-section-note">
                    {t('savings.deltaHint')} {hasSolar && t('savings.keepSolar')} {result.includes_shared && t('savings.shared')}
                </p>
                {!!warnings.length && <Notice tone="warning">{warnings.join(' ')}</Notice>}
                <ScenarioTable extra={extra} scenarios={totals} />
                {months.length === 1 ? (
                    <SolarNote solar={months[0].solar} minimum={result.minimum_pct} />
                ) : (
                    <Disclosure className="savings-months" summary={t('savings.monthly')} lazy>
                        <MonthlyComparison months={months} minimum={result.minimum_pct} />
                    </Disclosure>
                )}
            </section>
        </>
    )
}

function monthLabel(iso: string) {
    return formatMonthYear(new Date(iso), { timeZone: 'UTC' })
}

function kwh(value: number) {
    return formatKwh(value, { maxDecimals: 4 })
}

type PurchaseMetric = 'total_chf' | 'grid_kwh' | 'local_kwh'

function MonthlyValue({ row, metric, baseline }: {
    row: SavingsScenario | null
    metric: PurchaseMetric
    baseline?: boolean
}) {
    if (!row) return <td className="numeric">—</td>
    const format = metric === 'total_chf' ? formatChfAmount : kwh
    const delta = metric === 'total_chf' ? row.delta_chf : metric === 'grid_kwh' ? row.delta_grid_kwh : null
    return (
        <td className="numeric">
            {format(row[metric])}
            {!baseline && delta !== null && (
                <span className="savings-change"> ({delta > 0 ? '+' : ''}{format(delta)})</span>
            )}
        </td>
    )
}

function MonthlyComparison({ months, minimum }: { months: SavingsMonth[]; minimum: number }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const [metric, setMetric] = useState<PurchaseMetric | 'solar'>('total_chf')
    const options = [
        { value: 'total_chf', label: t('savings.total') },
        { value: 'grid_kwh', label: t('savings.grid') },
        { value: 'local_kwh', label: t('savings.local') },
        { value: 'solar', label: t('savings.selfUse') },
    ] as const
    const hasSolar = months.some(m => m.solar?.start)
    const columns = metric === 'solar'
        ? [t('savings.pvCoverage'), 'kWh', 'CHF']
        : [t('savings.with'), t('savings.without'), t('savings.higherShare')]
    return (
        <>
            <div className="filter-bar">
                <ChoiceFilter label={t('savings.monthly')} value={metric} onChange={setMetric}
                    options={options.filter(o => o.value !== 'solar' || hasSolar)} />
                {(metric === 'total_chf' || metric === 'grid_kwh') && (
                    <p className="form-section-note">{t('savings.inBrackets')}</p>
                )}
            </div>
            <div className="table-scroll">
                <table aria-label={options.find(o => o.value === metric)?.label}>
                    <thead><tr>
                        <th scope="col">{t('savings.month')}</th>
                        {columns.map(label => <th scope="col" key={label}>{label}</th>)}
                    </tr></thead>
                    <tbody>
                        {months.map(({ month, scenarios, solar }) => (
                            <tr key={month}>
                                <th scope="row">
                                    {monthLabel(month)}
                                    {metric === 'solar' && solar?.start && solar.end && (
                                        <span className="savings-window">
                                            {formatShortDate(solar.start, settings)} – {formatShortDate(solar.end, settings)}
                                        </span>
                                    )}
                                </th>
                                {metric === 'solar' ? <>
                                    <td className="numeric">{solarCoverage(solar, minimum)}</td>
                                    <td className="numeric">{solar?.self_kwh == null ? '—' : kwh(solar.self_kwh)}</td>
                                    <td className="numeric">{solar?.value_chf == null ? '—' : formatChfAmount(solar.value_chf)}</td>
                                </> : scenarios ? <>
                                    <MonthlyValue row={scenarios.baseline} metric={metric} baseline />
                                    <MonthlyValue row={scenarios.without_zev} metric={metric} />
                                    <MonthlyValue row={scenarios.more_local} metric={metric} />
                                </> : <td colSpan={3} className="muted">{t('savings.noReadings')}</td>}
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </>
    )
}

function solarCoverage(solar: SavingsMonth['solar'], minimum: number) {
    if (solar?.coverage_pct == null) return '—'
    return solar.reason === 'low_coverage' ? `< ${formatPercent(minimum)}` : formatPercent(solar.coverage_pct)
}

function SolarNote({ solar, minimum }: { solar: SavingsMonth['solar']; minimum: number }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    if (!solar?.start || !solar.end || solar.coverage_pct === null) return null
    return (
        <p className="muted">
            {t('savings.coverage', {
                from: formatShortDate(solar.start, settings), to: formatShortDate(solar.end, settings), coverage: solarCoverage(solar, minimum),
            })}
        </p>
    )
}

function ScenarioTable({ scenarios, extra }: { scenarios: SavingsScenarios; extra: number }) {
    const { t } = useTranslation()
    const rows = [
        [t('savings.baseline'), scenarios.baseline],
        [t('savings.without'), scenarios.without_zev],
        [t('savings.moreLocal', { count: extra }), scenarios.more_local],
    ] as const
    const columns = [t('savings.total'), t('savings.delta'), t('savings.grid'), t('savings.gridDelta'), t('savings.local')]
    return (
        <table className="compact-table savings-values">
            <thead><tr>
                <th scope="col">{t('savings.scenario')}</th>
                {columns.map(title => <th scope="col" key={title}>{title}</th>)}
            </tr></thead>
            <tbody>
                {rows.map(([label, row]) => (
                    <tr key={label}>
                        <th scope="row">{label}</th>
                        {row ? [formatChfAmount(row.total_chf), formatChfAmount(row.delta_chf), kwh(row.grid_kwh),
                            kwh(row.delta_grid_kwh), kwh(row.local_kwh)].map((value, index) => (
                            <td key={columns[index]} data-label={columns[index]} className="numeric">{value}</td>
                        )) : <td colSpan={columns.length}>—</td>}
                    </tr>
                ))}
            </tbody>
        </table>
    )
}
