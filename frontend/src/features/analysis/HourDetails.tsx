import { useTranslation } from 'react-i18next'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { formatKwh } from '../../lib/numbers'
import { signedEnergy } from './ChangeSummary'
import type { Consumption, Energy, Hour } from './consumption'

interface Props {
    data: Consumption
    earlier?: Consumption
    selected: number
    metric: keyof Energy
    metricLabel: string
    difference: boolean
}

function kwh(value: number) {
    return formatKwh(value, { maxDecimals: 3 })
}

export function HourDetails({ data, earlier, selected, metric, metricLabel, difference }: Props) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const date = (row: Hour) => formatShortDate(row.date, settings) + (row.repeated ? ' (2)' : '')
    const rows = [...data.hours].filter(([slot, row]) =>
        row.weekday * 24 + row.hour === selected && (!difference || earlier?.hours.has(slot)))
    if (!rows.length) return <p>{t('pages.analysis.missing')}</p>

    if (difference && earlier) {
        const pairs = rows.map(([slot, row]) => ({ slot, row, before: earlier.hours.get(slot)! }))
        const total = pairs.reduce((sum, { row, before }) => sum + row[metric] - before[metric], 0)
        return (
            <table className="compact-table analysis-pairs">
                <caption>{metricLabel} · {t('pages.analysis.sum', { amount: signedEnergy(total, 3) })}</caption>
                <thead><tr>
                    <th scope="col">{t('pages.analysis.now')}</th>
                    <th scope="col">{t('pages.analysis.before')}</th>
                    <th scope="col">{t('pages.analysis.difference')}</th>
                </tr></thead>
                <tbody>{pairs.map(({ slot, row, before }) => (
                    <tr key={slot}>
                        <th scope="row">{date(row)}<br />{kwh(row[metric])} kWh</th>
                        <td>{date(before)}<br />{kwh(before[metric])} kWh</td>
                        <td className="numeric">{signedEnergy(row[metric] - before[metric], 3)} kWh</td>
                    </tr>
                ))}</tbody>
            </table>
        )
    }

    return (
        <div className="table-scroll" tabIndex={0} role="region" aria-label={metricLabel}>
            <table className="compact-table analysis-values">
                <thead><tr>
                    <th scope="col">{t('pages.analysis.date')}</th>
                    <th scope="col">{t('pages.dashboard.consumption')} (kWh)</th>
                    <th scope="col">{t('pages.dashboard.chart.fromZev')} (kWh)</th>
                    <th scope="col">{t('pages.dashboard.chart.fromGrid')} (kWh)</th>
                </tr></thead>
                <tbody>{rows.map(([slot, row]) => (
                    <tr key={slot}>
                        <th scope="row">{date(row)}</th>
                        <td className="numeric">{kwh(row.total)}</td>
                        <td className="numeric">{kwh(row.local)}</td>
                        <td className="numeric">{kwh(row.grid)}</td>
                    </tr>
                ))}</tbody>
            </table>
        </div>
    )
}
