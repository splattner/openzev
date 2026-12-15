import { useTranslation } from 'react-i18next'
import { appLocale } from '../../lib/dates'
import { formatKwh, formatPercent } from '../../lib/numbers'
import { type monthlyTotals } from './consumption'

export function MonthlyTrend({ months }: { months: ReturnType<typeof monthlyTotals> }) {
    const { t } = useTranslation()
    const month = new Intl.DateTimeFormat(appLocale(), { month: 'short', year: 'numeric', timeZone: 'UTC' })
    const max = Math.max(...months.map(row => row.energy?.total ?? 0), 0.001)
    if (!months.some(row => row.energy)) return <p className="muted">{t('pages.analysis.empty')}</p>
    return (
        <>
            <p className="muted">{t('pages.analysis.trendNote')}</p>
            <div className="table-scroll" tabIndex={0} role="region" aria-label={t('pages.analysis.trend')}>
                <table className="compact-table analysis-values">
                    <thead><tr>
                        <th scope="col">{t('pages.dashboard.monthly')}</th>
                        <th scope="col">{t('pages.analysis.recordedDays')}</th>
                        <th scope="col">{t('pages.dashboard.consumption')} (kWh)</th>
                        <th scope="col">{t('pages.dashboard.chart.fromZev')} (kWh)</th>
                        <th scope="col">{t('pages.dashboard.chart.fromGrid')} (kWh)</th>
                        <th scope="col">{t('pages.dashboard.participantStats.fromZevShare')}</th>
                    </tr></thead>
                    <tbody>
                        {months.map(({ date, energy, days, expected }) => (
                            <tr key={date}>
                                <th scope="row">{month.format(new Date(date))}</th>
                                <td className="numeric">{days}/{expected}</td>
                                <td className="numeric">
                                    {energy ? formatKwh(energy.total) : '–'}
                                    {energy && <div className="analysis-month" aria-hidden="true">
                                        <i style={{ width: `${energy.local / max * 100}%` }} />
                                        <i style={{ width: `${energy.grid / max * 100}%` }} />
                                    </div>}
                                </td>
                                <td className="numeric">{energy ? formatKwh(energy.local) : '–'}</td>
                                <td className="numeric">{energy ? formatKwh(energy.grid) : '–'}</td>
                                <td className="numeric">{energy?.total ? formatPercent(energy.local / energy.total * 100, { maxDecimals: 0 }) : '–'}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </>
    )
}
