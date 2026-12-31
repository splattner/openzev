import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { formatKwh, formatPercent } from '../../lib/numbers'
import { type Comparison } from './consumption'

export function signedEnergy(value: number, decimals = 1) {
    const absolute = Math.abs(value)
    if (absolute < 0.0000005) return '0'
    const maxDecimals = absolute < 0.001 ? 6 : absolute < 0.1 ? 3 : decimals
    return (value > 0 ? '+' : '−') + formatKwh(absolute, { maxDecimals })
}

export function PairedHours({ comparison }: { comparison: Comparison }) {
    const { t } = useTranslation()
    const { expected, previousExpected, current } = comparison
    const coverage = t(expected === previousExpected ? 'pages.analysis.paired' : 'pages.analysis.pairedUnequal', {
        count: current.count, expected, previous: previousExpected,
    })
    return <>{coverage}{comparison.shifted && <> · {t('pages.analysis.shifted')}</>}</>
}

export function ChangeSummary({ comparison, selectedLabel, earlierLabel, qualityUrl }: {
    comparison: Comparison; selectedLabel: string; earlierLabel: string; qualityUrl?: string
}) {
    const { t } = useTranslation()
    const { current, earlier, sparse, atOldMix, expected, previousExpected } = comparison
    const partial = current.count < Math.min(expected, previousExpected)
    const gridChange = Math.round((current.grid - earlier.grid) * 1000) / 1000
    const verdict = gridChange === 0 ? 'pages.analysis.steady' : gridChange < 0 ? 'pages.analysis.less' : 'pages.analysis.more'
    const stats = [
        { label: t('pages.dashboard.chart.fromGrid'), value: current.grid, before: earlier.grid },
        { label: t('pages.dashboard.consumption'), value: current.total, before: earlier.total },
        { label: t('pages.dashboard.chart.fromZev'), value: current.local, before: earlier.local },
    ]
    return (
        <section className="card analysis-card analysis-summary">
            <div>
                <p className="analysis-kicker">{t('pages.analysis.vs', { selected: selectedLabel, period: earlierLabel })}</p>
                <h2>{t(sparse ? 'pages.analysis.sparse' : verdict, {
                    amount: formatKwh(Math.abs(gridChange), { maxDecimals: Math.abs(gridChange) < 0.1 ? 3 : 1 }),
                    count: current.count,
                })}</h2>
                {(partial || expected !== previousExpected || comparison.shifted) && <p><PairedHours comparison={comparison} /></p>}
                <p className="muted">{t('pages.analysis.observed')}</p>
                {partial && qualityUrl && <Link to={qualityUrl}>{t('pages.analysis.quality')}</Link>}
            </div>
            {sparse ? <p>{t('pages.analysis.inspectPairs')}</p> : (
                <div>
                    <dl className="analysis-stats">
                        {stats.map(({ label, value, before }) => (
                            <div key={label}>
                                <dt>{label}</dt>
                                <dd>{formatKwh(value, { withUnit: true })}</dd>
                                <dd>{t('pages.analysis.delta', { amount: signedEnergy(value - before) })}</dd>
                            </div>
                        ))}
                    </dl>
                    {current.share !== null && earlier.share !== null &&
                        <p className="muted">{t('pages.analysis.share', {
                            before: formatPercent(earlier.share, { maxDecimals: 0 }),
                            after: formatPercent(current.share, { maxDecimals: 0 }),
                        })}</p>}
                    {qualityUrl && atOldMix !== null && current.total > 0 && (
                        <p>{t('pages.analysis.effects', {
                            volume: signedEnergy(atOldMix - earlier.grid), mix: signedEnergy(current.grid - atOldMix),
                        })}</p>
                    )}
                </div>
            )}
        </section>
    )
}
