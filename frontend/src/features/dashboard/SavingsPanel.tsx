import axios from 'axios'
import { faChevronDown } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { Disclosure } from '../../components/Disclosure'
import { EmptyState } from '../../components/EmptyState'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { StatCard } from '../../components/StatCard'
import { fetchSavings, fetchSavingsOptions } from '../../lib/api/metering'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { daysInPeriod, formatMonthName, formatMonthYear } from '../../lib/dates'
import { formatChf, formatChfAmount, formatKwh, formatNumber, formatPercent } from '../../lib/numbers'
import { useMinWidth } from '../../lib/useMinWidth'
import type { BillingRange } from '../../lib/useBillingPeriodParams'
import type { AppSettings, SavingsEstimate, SavingsParams, SavingsParticipant, SavingsReference, SavingsScenarios } from '../../types/api'
import type { SavingsScope } from './dashboardShared'

function referencePrice(reference: SavingsReference) {
    return reference.prices.map(({ year, chf_per_kwh }) =>
        `${year} · ${formatNumber(Number(chf_per_kwh), { minDecimals: 2, maxDecimals: 5 })} CHF/kWh`
    ).join(' / ')
}

function consumptionSites(rows: SavingsParticipant[], managed: boolean, settings: AppSettings) {
    const counts = new Map<string, number>()
    const dates = new Map<string, number>()
    const sites = rows.map(({ id, name, meters, valid_from }) => {
        const locations = [...new Set(meters.map(m => m.location || m.meter_id))].join(', ')
        const label = managed && locations ? `${name} · ${locations}` : locations || name
        const dated = `${label} · ${valid_from}`
        counts.set(label, (counts.get(label) ?? 0) + 1)
        dates.set(dated, (dates.get(dated) ?? 0) + 1)
        return { id, label, dated, valid_from, meters }
    })
    return sites.map(({ id, label, dated, valid_from, meters }) => {
        if (counts.get(label) === 1) return { id, label }
        const detail = dates.get(dated) === 1
            ? formatShortDate(valid_from, settings)
            : meters.map(m => m.meter_id).join(', ') || id.slice(0, 8)
        return { id, label: `${label} · ${detail}` }
    })
}

export function SavingsPanel({ userId, zevId, participants, canManage, period }: SavingsScope & { period: BillingRange }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const [participant, setParticipant] = useState(participants[0]?.id ?? '')
    const [source, setSource] = useState<string | null>(null)
    const [price, setPrice] = useState('')
    const [extra, setExtra] = useState('20')
    const [submitted, setSubmitted] = useState<SavingsParams | null>(null)
    const tooLong = daysInPeriod(period.from, period.to) > 366
    const range = { zev_id: zevId, date_from: period.from, date_to: period.to }
    const options = useQuery({
        queryKey: queryKeys.metering.savingsOptions(userId, canManage, range),
        queryFn: ({ signal }) => fetchSavingsOptions(range, signal),
        enabled: !tooLong,
        gcTime: 0,
        staleTime: Infinity,
        retry: false,
    })
    const ownIds = new Set(participants.map(p => p.id))
    const own = ownIds.has(participant)
    const available = (options.data?.participants ?? []).filter(row => canManage || ownIds.has(row.id))
    const choices = consumptionSites(available, canManage, settings).map(({ id, label }) => ({
        id, label: canManage && ownIds.has(id) ? `${label} (${t('pages.dashboard.youBadge')})` : label,
    }))
    const selected = choices.find(row => row.id === participant)
    const references = options.data?.references ?? []
    const reference = references.find(row => row.source === (source ?? 'H4'))
    if (submitted && (submitted.date_from !== period.from || submitted.date_to !== period.to || !selected)) {
        setSubmitted(null)
    }

    if (!tooLong && options.isPending) return <PageSkeleton variant="card" />
    if (options.isError && axios.isAxiosError(options.error) && options.error.response?.status === 404) {
        return <Notice tone="error">{t('savings.denied')}</Notice>
    }
    if (options.isError) return (
        <Notice tone="error" onRetry={() => void options.refetch()} isRetrying={options.isFetching}>
            {t('savings.optionsFailed')}
        </Notice>
    )
    if (!tooLong && !choices.length) return <EmptyState titleKey="savings.empty" />

    return (
        <>
            <section className="card page-stack">
                {tooLong && <Notice tone="warning">{t('savings.limit')}</Notice>}
                <form onChange={() => setSubmitted(null)} onSubmit={event => {
                    event.preventDefault()
                    if (!tooLong && selected) setSubmitted({
                        ...range, participant_id: participant, extra_local_pct: Number(extra),
                        ...(!own && { managed: true }),
                        ...(reference ? { reference: reference.source } : { grid_chf_per_kwh: price }),
                    })
                }}>
                    {!tooLong && (canManage || choices.length > 1 || !selected) && (
                        <label>
                            <span>{t(canManage ? 'savings.participantSite' : 'savings.site')}</span>
                            <span className="savings-site">
                                <select name="participant_id" required value={selected?.id ?? ''} onChange={e => setParticipant(e.target.value)}>
                                    {(!selected || !participants.length) && <option value="">{t('savings.choose')}</option>}
                                    {choices.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
                                </select>
                                <span aria-hidden="true">
                                    {selected?.label ?? t('savings.choose')}
                                    <FontAwesomeIcon icon={faChevronDown} size="xs" />
                                </span>
                            </span>
                            {!own && <small className="muted">{t('savings.official')}</small>}
                        </label>
                    )}
                    <div className="form-grid form-grid--fit">
                        {!!references.length && (
                            <label>
                                <span>{t('savings.source')}</span>
                                <select name="reference" value={reference?.source ?? ''} onChange={e => setSource(e.target.value)}>
                                    {references.map(row => (
                                        <option key={row.source} value={row.source}>
                                            {t('savings.profile', {
                                                code: row.source, kwh: row.annual_kwh,
                                            })}
                                        </option>
                                    ))}
                                    <option value="">{t('savings.manual')}</option>
                                </select>
                                {reference && (
                                    <small className="muted">
                                        {t(`savings.profiles.${reference.source}`)} · {' '}
                                        {referencePrice(reference)}
                                    </small>
                                )}
                            </label>
                        )}
                        {!reference && (
                            <label>
                                <span>{t('savings.price')}</span>
                                <input name="grid_chf_per_kwh" type="number" required min="0" max="99.99999" step="0.00001" inputMode="decimal"
                                    value={price} onChange={e => { setSource(''); setPrice(e.target.value) }} />
                                <small className="muted">
                                    {!tooLong && !references.length && <>{t('savings.noReference')}{' '}</>}
                                    {t('savings.priceHint')}
                                </small>
                            </label>
                        )}
                        <label>
                            <span>{t('savings.share')}</span>
                            <input name="extra_local_pct" type="number" required min="0" max="100" step="1"
                                value={extra} onChange={e => setExtra(e.target.value)} />
                            <small className="muted">{t('savings.shareHint')}</small>
                        </label>
                    </div>
                    <button type="submit" className="button button-primary" disabled={tooLong || !selected || !!submitted}>{t('savings.calculate')}</button>
                </form>
                <p className="muted form-section-note">
                    {reference && t('savings.profileHint')}{' '}
                    {t('savings.assumptions')}
                </p>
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

    return <SavingsComparison result={result} params={params} />
}

type Estimate = Extract<SavingsEstimate, { unavailable: null }>

function SavingsComparison({ result, params }: { result: Estimate; params: SavingsParams }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const [ref, wide] = useMinWidth<HTMLElement>(42)
    const { totals, months, behind_meter: hasSolar } = result
    const saved = totals.without_zev.delta_chf
    // The API returns costs relative to the ZEV. Only the higher-share comparison reverses that sign.
    const additional = totals.more_local ? -totals.more_local.delta_chf : null
    const compareLocal = params.extra_local_pct > 0
    const separate = !wide && compareLocal
    const layout = wide && compareLocal ? 'combined' : 'zev'
    const hasLoss = months.some(({ scenarios }) => scenarios && (
        scenarios.without_zev.delta_chf < 0 || (scenarios.more_local?.delta_chf ?? 0) > 0
    ))
    const gaps = months.filter(m => m.incomplete).map(m => monthLabel(m.month))
    const notes = [
        hasLoss && t('savings.lossHint'),
        result.includes_shared && t('savings.shared'),
        hasSolar && t('savings.keepSolar'),
    ].filter(Boolean)
    const priceHint = result.reference
        ? `${t('savings.elcom', { code: result.reference.source })} · ${referencePrice(result.reference)}`
        : t('savings.atPrice', { price: formatNumber(Number(params.grid_chf_per_kwh), { minDecimals: 2, maxDecimals: 5 }) })

    return (
        <section ref={ref} className="page-stack savings-comparison">
            <div className="card-header">
                <h3>{t('savings.comparison')}</h3>
                <span className="muted">{formatShortDate(params.date_from, settings)} – {formatShortDate(params.date_to, settings)}</span>
            </div>
            <div className="stat-grid" aria-live="polite">
                <StatCard accent label={t(saved < 0 ? 'savings.extraCost' : 'savings.saved')} currency="CHF"
                    value={formatChfAmount(Math.abs(saved))} hint={priceHint} />
                {compareLocal && (
                    <StatCard label={t(additional !== null && additional < 0 ? 'savings.additionalCost' : 'savings.possible')} currency="CHF"
                        value={additional === null ? null : formatChfAmount(Math.abs(additional))}
                        hint={t('savings.moreLocal', { count: params.extra_local_pct })} />
                )}
            </div>
            {!!gaps.length && <Notice tone="warning">{t('savings.partial', { months: gaps.join(', ') })}</Notice>}
            {compareLocal && !totals.more_local && <Notice tone="warning">{t('savings.missingLocal')}</Notice>}
            <section className="table-card">
                <ComparisonTable result={result} layout={layout} />
            </section>
            {separate && (
                <Disclosure className="card" summary={t('savings.higherShare')} lazy>
                    <ComparisonTable result={result} layout="local" />
                </Disclosure>
            )}
            <Disclosure className="card savings-energy" lazy summary={<>
                <span>{t('savings.energy')}</span>
                <span className="savings-energy-hint">{t('savings.energyHint', {
                    grid: formatKwh(totals.baseline.grid_kwh, { maxDecimals: 2 }),
                    local: formatKwh(totals.baseline.local_kwh, { maxDecimals: 2 }),
                })}</span>
            </>}>
                <ComparisonTable result={result} layout={layout} energy />
                {separate && <ComparisonTable result={result} layout="local" energy />}
            </Disclosure>
            {hasSolar && <SolarComparison result={result} />}
            {!!notes.length && <p className="form-section-note">{notes.join(' ')}</p>}
        </section>
    )
}

function monthLabel(iso: string) {
    return formatMonthYear(new Date(iso), { timeZone: 'UTC' })
}

function kwh(value: number) {
    return formatNumber(value, { minDecimals: 4, maxDecimals: 4 })
}

type TableLayout = 'zev' | 'local' | 'combined'

function ComparisonTable({ result, layout, energy = false }: {
    result: Estimate
    layout: TableLayout
    energy?: boolean
}) {
    const { t } = useTranslation()
    const zev = layout !== 'local'
    const local = layout !== 'zev'
    const reference = zev || !energy
    const localColumns = energy ? 3 : 2
    const columns = Number(reference) + (zev ? 2 : 0) + (local ? localColumns : 0)
    const { months, totals } = result
    const sameYear = months[0].month.slice(0, 4) === months[months.length - 1].month.slice(0, 4)
    const monthName = sameYear ? formatMonthName : formatMonthYear
    const title = t(energy ? 'savings.energy' : 'savings.comparison')

    function row(label: string, data: SavingsScenarios | null) {
        if (!data) return <tr key={label}>
            <th scope="row">{label}</th>
            <td colSpan={columns} className="muted">{t('savings.noReadings')}</td>
        </tr>
        const { baseline, without_zev: without, more_local: more } = data
        return (
            <tr key={label}>
                <th scope="row">{label}</th>
                {reference && <td className="numeric">
                    {energy ? kwh(without.grid_kwh) : formatChfAmount((zev ? without : baseline).total_chf)}
                </td>}
                {zev && <>
                    <td className="numeric savings-group">{energy ? kwh(baseline.grid_kwh) : formatChfAmount(baseline.total_chf)}</td>
                    {energy ? <td className="numeric">{kwh(baseline.local_kwh)}</td> : <Saving amount={without.delta_chf} highlight />}
                </>}
                {local && <>
                    <td className="numeric savings-group">{!more ? '—' : energy ? kwh(more.grid_kwh) : formatChfAmount(more.total_chf)}</td>
                    {energy ? <>
                        <td className="numeric">{more ? kwh(more.local_kwh) : '—'}</td>
                        <td className="numeric">{more ? kwh(-more.delta_grid_kwh || 0) : '—'}</td>
                    </> : <Saving amount={more ? -more.delta_chf : null} highlight={!zev} />}
                </>}
            </tr>
        )
    }

    return (
        <div className="table-scroll">
            <table className="savings-values" aria-label={local && !zev ? `${title} · ${t('savings.higherShare')}` : title}>
                <colgroup span={reference ? 2 : 1} />
                {zev && <colgroup span={2} />}
                {local && <colgroup span={localColumns} />}
                <thead>
                    <tr>
                        <th scope="col" rowSpan={2}>{t('savings.month')}</th>
                        {reference && <th scope="col" rowSpan={2}>{t(zev ? 'savings.without' : 'savings.with')}</th>}
                        {zev && <th scope="colgroup" colSpan={2}>{t('savings.with')}</th>}
                        {local && <th scope="colgroup" colSpan={localColumns}>{t('savings.higherShare')}</th>}
                    </tr>
                    <tr>
                        {zev && <>
                            <th scope="col" className="savings-group">{t(energy ? 'savings.grid' : 'savings.cost')}</th>
                            <th scope="col">{t(energy ? 'savings.local' : 'savings.saving')}</th>
                        </>}
                        {local && <>
                            <th scope="col" className="savings-group">{t(energy ? 'savings.grid' : 'savings.cost')}</th>
                            {energy && <th scope="col">{t('savings.local')}</th>}
                            <th scope="col">{t(energy ? 'savings.lessGrid' : 'savings.additional')}</th>
                        </>}
                    </tr>
                </thead>
                <tbody>{months.map(m => row(monthName(new Date(m.month), {
                    timeZone: 'UTC', month: layout === 'combined' ? 'long' : 'short',
                }), m.scenarios))}</tbody>
                {months.length > 1 && <tfoot>{row(t('savings.total'), totals)}</tfoot>}
            </table>
        </div>
    )
}

function Saving({ amount, highlight }: { amount: number | null; highlight: boolean }) {
    return <td className={highlight ? 'numeric savings-amount' : 'numeric'} data-loss={amount !== null && amount < 0}>
        {amount === null ? '—' : formatChfAmount(amount)}
    </td>
}

function SolarComparison({ result }: { result: Estimate }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { solar, months, minimum_pct } = result
    const single = months.length === 1 ? months[0].solar : null
    const low = months.some(m => m.solar?.reason === 'low_coverage')
    const minimum = formatPercent(minimum_pct)
    return (
        <section className="card page-stack savings-solar">
            <div className="card-header">
                <h3>{t('savings.pvSaved')}</h3>
                <strong>{solar ? formatChf(solar.value_chf) : '—'}</strong>
            </div>
            {solar ? (
                <p className="form-section-note">
                    {t('savings.measured', { kwh: formatKwh(solar.self_kwh, { maxDecimals: 4 }) })}
                    {single?.start && single.end && ` · ${formatShortDate(single.start, settings)} – ${formatShortDate(single.end, settings)}`}
                    {single?.coverage_pct != null && ` · ${t('savings.pvCoverage')} ${formatPercent(single.coverage_pct)}`}
                </p>
            ) : <Notice tone="warning">{low ? t('savings.low', { minimum }) : t('savings.netOnly')}</Notice>}
            {(!solar || months.length > 1) && months.some(m => m.solar?.start) && (
                <Disclosure summary={t('savings.selfUse')} lazy>
                    <div className="table-scroll">
                        <table aria-label={t('savings.selfUse')}>
                            <thead><tr>
                                <th scope="col">{t('savings.month')}</th>
                                <th scope="col">{t('savings.pvCoverage')}</th>
                                <th scope="col">kWh</th>
                                <th scope="col">CHF</th>
                            </tr></thead>
                            <tbody>
                                {months.map(({ month, solar: data }) => (
                                    <tr key={month}>
                                        <th scope="row">
                                            {monthLabel(month)}
                                            {data?.start && data.end && <span className="savings-window">
                                                {formatShortDate(data.start, settings)} – {formatShortDate(data.end, settings)}
                                            </span>}
                                        </th>
                                        <td className="numeric">{data?.coverage_pct == null ? '—' :
                                            data.reason === 'low_coverage' && data.coverage_pct >= minimum_pct
                                                ? `< ${minimum}` : formatPercent(data.coverage_pct)}</td>
                                        <td className="numeric">{data?.self_kwh == null ? '—' : kwh(data.self_kwh)}</td>
                                        <td className="numeric">{data?.value_chf == null ? '—' : formatChfAmount(data.value_chf)}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </Disclosure>
            )}
        </section>
    )
}
