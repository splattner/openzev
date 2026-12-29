import { useTranslation } from 'react-i18next'
import { Disclosure } from '../../components/Disclosure'
import { Notice } from '../../components/Notice'
import { StatCard } from '../../components/StatCard'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { formatMonthName, formatMonthYear } from '../../lib/dates'
import { formatChf, formatChfAmount, formatKwh, formatNumber, formatPercent, parseChf } from '../../lib/numbers'
import { useMinWidth } from '../../lib/useMinWidth'
import type { SavingsEstimate, SavingsParams, SavingsScenarios } from '../../types/api'
import { savingsMonth, savingsUnitPrice } from './dashboardShared'

type Estimate = Extract<SavingsEstimate, { unavailable: null }>

// The API returns costs relative to the ZEV. Only the higher-share comparison reverses that sign.
function additionalSavings(scenarios: SavingsScenarios) {
    const delta = parseChf(scenarios.more_local?.delta_chf)
    return delta === null ? null : -delta
}

export function SavingsComparison({ result, params }: { result: Estimate; params: SavingsParams }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const [ref, wide] = useMinWidth<HTMLElement>(42)
    const { totals, months, behind_meter: hasSolar } = result
    const saved = parseChf(totals.without_zev.delta_chf)
    const additional = additionalSavings(totals)
    const compareLocal = params.extra_local_pct > 0
    const separate = !wide && compareLocal
    const layout = wide && compareLocal ? 'combined' : 'zev'
    const hasLoss = months.some(({ scenarios }) => scenarios && (
        scenarios.without_zev.delta_chf < 0 || (scenarios.more_local?.delta_chf ?? 0) > 0
    ))
    const gaps = months.filter(m => m.incomplete).map(m => savingsMonth(m.month))
    const notes = [
        hasLoss && t('savings.lossHint'),
        result.includes_shared && t('savings.shared'),
        hasSolar && t('savings.keepSolar'),
    ].filter(Boolean)
    const gridPrice = formatChfAmount(params.grid_chf_per_kwh, { maxDecimals: 5 })
    const priceHint = result.reference
        ? [
            t('savings.elcom', { code: result.reference.source }),
            result.reference.prices.map(({ year, chf_per_kwh }) => `${year} · ${savingsUnitPrice(chf_per_kwh)}`).join(' / '),
        ].join(' · ')
        : gridPrice === '—' ? gridPrice : t('savings.atPrice', { price: gridPrice })

    return (
        <section ref={ref} className="page-stack savings-comparison">
            <div className="card-header">
                <h3>{t('savings.comparison')}</h3>
                <span className="muted">{formatShortDate(params.date_from, settings)} – {formatShortDate(params.date_to, settings)}</span>
            </div>
            <div className="stat-grid" aria-live="polite">
                <StatCard accent label={t(saved !== null && saved < 0 ? 'savings.extraCost' : 'savings.saved')} currency="CHF"
                    value={saved === null ? null : formatChfAmount(Math.abs(saved))} hint={priceHint} />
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
                    </> : <Saving amount={additionalSavings(data)} highlight={!zev} />}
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
                                            {savingsMonth(month)}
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
