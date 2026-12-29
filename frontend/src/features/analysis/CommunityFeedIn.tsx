import { useTranslation } from 'react-i18next'
import { formatKwh } from '../../lib/numbers'
import { type Consumption, feedInHours } from './consumption'

export function CommunityFeedIn({ data }: { data: Consumption }) {
    const { t } = useTranslation()
    const rows = feedInHours(data)
    const top = rows.filter(row => row.positive).slice(0, 3)
    return (
        <div>
            <h2 className="section-title">{t('pages.analysis.exports')}</h2>
            {!rows.length ? <p>{t('pages.analysis.noPattern')}</p> : !top.length ? (
                <p>{t('pages.analysis.zeroExport', { count: rows.reduce((n, row) => n + row.count, 0) })}</p>
            ) : (
                <>
                    <p className="muted">{t('pages.analysis.exportHint')}</p>
                    <ol className="analysis-ranking">
                        {top.map(row => (
                            <li key={row.hour}>
                                <strong>{String(row.hour).padStart(2, '0')}:00</strong>
                                <span>
                                    {t('pages.analysis.frequency', { positive: row.positive, count: row.count })}
                                    {row.expected > row.count && <> · {t('pages.analysis.gaps', { count: row.expected - row.count })}</>}
                                </span>
                                <strong>{formatKwh(row.value, { maxDecimals: 4, withUnit: true })}</strong>
                            </li>
                        ))}
                    </ol>
                </>
            )}
            {data.productionOnly > 0 && <p>{t('pages.analysis.productionOnly', { count: data.productionOnly })}</p>}
        </div>
    )
}
