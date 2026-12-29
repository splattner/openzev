import { useTranslation } from 'react-i18next'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Disclosure } from '../../components/Disclosure'
import { CHART_AXIS_TICK, CHART_TOOLTIP_STYLE, ChartLegendSwatch } from '../../lib/chartTheme'
import { AXIS_COLOR, CHART_GRID, CHART_GRIDLINE, CHART_LOCAL } from '../../lib/chartTokens'
import { hourlyKwhTick, hourlyKwhTooltipValue } from '../../lib/dashboardFormatting'
import { formatKwh } from '../../lib/numbers'
import { type Comparison, type Consumption, dailyProfile } from './consumption'

type Profile = Comparison['current']

export function PersonalProfile({ data, label }: { data: Consumption; label: string }) {
    const { t } = useTranslation()
    const daily = dailyProfile(data)
    const peak = daily.profile.reduce((best, point) => (point.grid ?? 0) > (best.grid ?? 0) ? point : best)
    return (
        <section className="card analysis-card">
            <h2 className="section-title">{t('pages.analysis.personalProfile')}</h2>
            <p className="muted">{label} · {t('pages.analysis.mean', { available: data.hours.size, expected: data.expected })}</p>
            {peak.grid !== null && peak.grid > 0 && (
                <p>{t('pages.analysis.peakGrid', {
                    time: hourLabel(peak.hour), amount: formatKwh(peak.grid, { maxDecimals: peak.grid < 0.001 ? 6 : 3 }), count: peak.count, expected: data.expectedByHour[peak.hour],
                })}</p>
            )}
            <EnergyProfiles profiles={[{ label, data: daily }]} />
            <p className="muted">{t('pages.analysis.shareHint')}</p>
        </section>
    )
}

export function EnergyProfiles({ profiles }: { profiles: { label: string; data: Profile }[] }) {
    const { t } = useTranslation()
    const max = Math.max(...profiles.flatMap(({ data }) =>
        data.profile.map(point => (point.local ?? 0) + (point.grid ?? 0))))
    const local = t('pages.dashboard.chart.fromZev')
    const grid = t('pages.dashboard.chart.fromGrid')

    return (
        <>
            <div className="balance-chart-grid">
                {profiles.map(({ label, data }) => (
                    <div key={label}>
                        {profiles.length > 1 && <h3 className="balance-chart-label">{label}</h3>}
                        <dl className="analysis-totals">
                            <div>
                                <dt><ChartLegendSwatch color={CHART_LOCAL} />{local}</dt>
                                <dd>{formatKwh(data.local, { withUnit: true })}</dd>
                            </div>
                            <div>
                                <dt><ChartLegendSwatch color={CHART_GRID} />{grid}</dt>
                                <dd>{formatKwh(data.grid, { withUnit: true })}</dd>
                            </div>
                        </dl>
                        <ResponsiveContainer width="100%" height={180}>
                            <BarChart data={data.profile} margin={{ left: 0, right: 4, top: 6 }} title={label}>
                                <CartesianGrid stroke={CHART_GRIDLINE} strokeDasharray="3 3" vertical={false} />
                                <XAxis dataKey="hour" tick={CHART_AXIS_TICK} stroke={AXIS_COLOR} interval={2} tickFormatter={hourLabel} />
                                <YAxis tick={CHART_AXIS_TICK} tickFormatter={value => formatKwh(value, { maxDecimals: max < 0.1 ? 4 : 2 })} stroke={AXIS_COLOR} width={46} domain={[0, max || 1]} />
                                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} formatter={hourlyKwhTooltipValue} labelFormatter={hourLabel} />
                                <Bar dataKey="local" name={local} stackId="supply" fill={CHART_LOCAL} isAnimationActive={false} />
                                <Bar dataKey="grid" name={grid} stackId="supply" fill={CHART_GRID} radius={[2, 2, 0, 0]} isAnimationActive={false} />
                            </BarChart>
                        </ResponsiveContainer>
                    </div>
                ))}
            </div>
            <Disclosure summary={t('pages.analysis.table')} lazy>
                <div className="table-scroll" tabIndex={0} role="region" aria-label={t('pages.analysis.sources')}>
                    <table className="compact-table analysis-values">
                        <thead>
                            <tr>
                                <th scope="col">{t('common.timeHours')}</th>
                                {profiles.flatMap(({ label }) => [local, grid].map(source => (
                                    <th scope="col" key={label + source}>{label}<br />{source} (kWh)</th>
                                )))}
                            </tr>
                        </thead>
                        <tbody>
                            {profiles[0].data.profile.map(({ hour }) => (
                                <tr key={hour}>
                                    <th scope="row">{hourLabel(hour)}</th>
                                    {profiles.flatMap(({ data }) => [data.profile[hour].local, data.profile[hour].grid]).map((value, index) => (
                                        <td key={index} className="numeric">{value === null ? '—' : hourlyKwhTick(value)}</td>
                                    ))}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </Disclosure>
        </>
    )
}

function hourLabel(value: unknown) {
    return `${String(value).padStart(2, '0')}:00`
}
