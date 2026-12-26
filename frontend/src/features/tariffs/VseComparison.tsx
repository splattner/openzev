import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import { formatNumber } from '../../lib/numbers'
import type { ElcomReference, VseTariffCandidate } from '../../types/api'
import { compareVseSelection } from './compareVseSelection'

function rate(value: number) {
    return formatNumber(value, { maxDecimals: 3 })
}

export function VseComparison({ reference, candidates, selected }: {
    reference: ElcomReference
    candidates: VseTariffCandidate[]
    selected: ReadonlySet<string>
}) {
    const { t } = useTranslation()
    const comparison = compareVseSelection(reference, candidates, selected)
    if (!comparison) return null

    const { fees, total, benchmark, shortfall, comparable, possibleMissingLevy, unitMismatch } = comparison
    return (
        <div>
            <p className="m-0">
                {t('pages.tariffs.import.comparison', {
                    year: reference.year, category: reference.category,
                    total: rate(total), benchmark: rate(benchmark),
                })}
            </p>
            <p className="muted m-0">
                {t('pages.tariffs.import.comparisonScope')}{' '}
                {fees > 0 && t('pages.tariffs.import.comparisonFees', {
                    fees: rate(fees), kwh: formatNumber(reference.annual_kwh),
                })}
            </p>
            {!comparable && <p className="muted m-0">{t('pages.tariffs.import.partialSelection')}</p>}
            {possibleMissingLevy && (
                <Notice tone="warning">
                    {t('pages.tariffs.import.missingLevy', {
                        shortfall: rate(shortfall), selected: rate(comparison.coreTotal), expected: rate(comparison.coreBenchmark),
                    })}
                </Notice>
            )}
            {unitMismatch && <Notice tone="warning">{t('pages.tariffs.import.unitMismatch')}</Notice>}
        </div>
    )
}
