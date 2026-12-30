import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Disclosure } from '../../components/Disclosure'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { CHART_AXIS_TICK, CHART_TOOLTIP_STYLE, chartAxisLabel } from '../../lib/chartTheme'
import { AXIS_COLOR, CHART_CONSUMPTION, CHART_GRIDLINE } from '../../lib/chartTokens'
import { formatNumber } from '../../lib/numbers'
import { type Consumption, loadDuration } from './consumption'

function power(value: number) {
    return formatNumber(value, { maxDecimals: 3 })
}

export function LoadDuration({ data }: { data: Consumption }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const points = useMemo(() => loadDuration(data), [data])
    const title = t('pages.analysis.loadDuration')
    if (!points.length) return (
        <section className="card analysis-card analysis-duration">
            <h2 className="section-title">{title}</h2>
            <p className="muted">{t('pages.analysis.loadUnavailable')}</p>
        </section>
    )
    const time = ({ date, hour, repeated }: typeof points[number]) =>
        `${formatShortDate(date, settings)} ${String(hour).padStart(2, '0')}:00${repeated ? ' (2)' : ''}`
    const ticks = [...new Set([0, 0.25, 0.5, 0.75, 1].map(fraction => Math.ceil(points.length * fraction)))]

    return (
        <section className="card analysis-card analysis-duration">
            <h2 className="section-title">{title}</h2>
            <p>{t('pages.analysis.loadPeak', {
                peak: power(points[0].kw), available: points.length, expected: data.expected,
            })}</p>
            <p className="muted">{t('pages.analysis.loadHint')}</p>
            <ResponsiveContainer width="100%" height={180}>
                <LineChart data={points} title={title} margin={{ left: 0, right: 16, top: 18, bottom: 12 }}>
                    <CartesianGrid stroke={CHART_GRIDLINE} strokeDasharray="3 3" vertical={false} />
                    <XAxis type="number" domain={[0, points.length]} dataKey="rank" ticks={ticks} interval={0} tick={CHART_AXIS_TICK}
                        stroke={AXIS_COLOR} label={chartAxisLabel(t('pages.analysis.loadHours'))} />
                    <YAxis tick={CHART_AXIS_TICK} stroke={AXIS_COLOR} width="auto" unit={'\u00a0kW'}
                        tickFormatter={value => formatNumber(value, { maxDecimals: 5 })}
                        domain={[0, points[0].kw ? 'auto' : 1]} />
                    <Tooltip contentStyle={CHART_TOOLTIP_STYLE}
                        formatter={value => `${power(Number(value))} kW`}
                        labelFormatter={value => {
                            const point = points[Number(value) - 1]
                            return point ? `${point.rank} h · ${time(point)}` : ''
                        }} />
                    {/* Each rank covers (rank − 1, rank]. Draw the first hour without a fake tooltip row. */}
                    <ReferenceLine segment={[{ x: 0, y: points[0].kw }, { x: 1, y: points[0].kw }]}
                        stroke={CHART_CONSUMPTION} strokeWidth={2} />
                    <Line dataKey="kw" name={t('pages.analysis.load')} type="stepBefore" stroke={CHART_CONSUMPTION}
                        strokeWidth={2} dot={points.length === 1} isAnimationActive={false} />
                </LineChart>
            </ResponsiveContainer>
            <Disclosure summary={t('pages.analysis.loadTable')} lazy>
                <RankedHours points={points} time={time} />
            </Disclosure>
        </section>
    )
}

type Points = ReturnType<typeof loadDuration>

function RankedHours({ points, time }: { points: Points; time: (point: Points[number]) => string }) {
    const { t } = useTranslation()
    return (
        <div className="table-scroll" tabIndex={0} role="region" aria-label={t('pages.analysis.loadDuration')}>
            <table className="compact-table analysis-values">
                <thead><tr>
                    <th scope="col">{t('pages.analysis.loadRank')}</th>
                    <th scope="col">{t('pages.analysis.date')}</th>
                    <th scope="col">{t('pages.analysis.load')} (kW)</th>
                </tr></thead>
                <tbody>{points.map(point => (
                    <tr key={point.rank}>
                        <th scope="row">{point.rank}</th>
                        <td className="numeric">{time(point)}</td>
                        <td className="numeric">{power(point.kw)}</td>
                    </tr>
                ))}</tbody>
            </table>
        </div>
    )
}
