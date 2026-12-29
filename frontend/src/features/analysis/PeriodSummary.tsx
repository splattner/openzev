import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import { formatKwh } from '../../lib/numbers'
import type { BillingRange } from '../../lib/billingPeriod'
import { signedEnergy } from './ChangeSummary'
import { type Consumption, periodTotals } from './consumption'

type Period = { range: BillingRange; label: string; data: Consumption }

export function PeriodSummary({ selected, earlier, communityAccess }: {
    selected: Period; earlier: Period; communityAccess: boolean
}) {
    const { t } = useTranslation()
    const periods = [selected, earlier].map(({ label, range, data }) => ({ label, range, totals: periodTotals(data) }))
    const sparse = periods.some(({ totals }) => totals.sparse)
    const change = (periods[0].totals.gridWh - periods[1].totals.gridWh) / 1000
    const missingEarlier = !periods[1].totals.count
    const partial = periods.some(({ totals }) => totals.count < totals.expected)
    const metrics = [
        { key: 'grid', label: t('pages.dashboard.chart.fromGrid') },
        { key: 'total', label: t('pages.dashboard.consumption') },
        { key: 'local', label: t('pages.dashboard.chart.fromZev') },
    ] as const

    return (
        <section className="card analysis-card analysis-periods">
            <h2 className="section-title">{sparse ? t('pages.analysis.noPattern')
                : t('pages.analysis.gridDelta', { amount: signedEnergy(change) })}</h2>
            {missingEarlier && <Notice tone="warning">{t('pages.analysis.noComparison', { period: earlier.label })}</Notice>}
            {!sparse && partial && <Notice tone="warning">{t('pages.analysis.partialTotals')}</Notice>}
            <div className="analysis-summary">
                {periods.map(({ label, range, totals }) => (
                    <div key={range.from}>
                        <h3 className="balance-chart-label">{label}</h3>
                        <p className="muted">{t('pages.analysis.coverage', {
                            hours: totals.count, expected: totals.expected, recorded: totals.recordedDays, days: totals.days,
                        })}</p>
                        {!sparse && <dl className="analysis-stats">
                            {metrics.map(({ key, label: metricLabel }) => (
                                <div key={key}>
                                    <dt>{metricLabel}</dt>
                                    <dd>{formatKwh(totals[key], { maxDecimals: totals[key] < 1 ? 3 : 1 })} kWh</dd>
                                    {totals.daily && <dd>{t('pages.analysis.perDay', {
                                        value: formatKwh(totals.daily[key], { maxDecimals: totals.daily[key] < 0.01 ? 5 : 2 }),
                                    })}</dd>}
                                </div>
                            ))}
                        </dl>}
                        {communityAccess && totals.count < totals.expected && (
                            <Link to={`/metering/quality?period_start=${range.from}&period_end=${range.to}`}>{t('pages.analysis.quality')}</Link>
                        )}
                    </div>
                ))}
            </div>
            {!sparse && <p className="muted">{t('pages.analysis.perDayHint')}</p>}
        </section>
    )
}
