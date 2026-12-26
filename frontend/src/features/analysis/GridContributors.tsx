import { useTranslation } from 'react-i18next'
import { signedEnergy } from './ChangeSummary'
import type { gridChanges } from './consumption'

interface Props {
    contributions: ReturnType<typeof gridChanges>
    labelFor: (index: number) => string
    onInspect: (index: number, opener: HTMLElement) => void
}

export function GridContributors({ contributions, labelFor, onInspect }: Props) {
    const { t } = useTranslation()
    return (
        <div>
            <h2 className="section-title">{t('pages.analysis.contributors')}</h2>
            <p className="muted">{t('pages.analysis.contributorHint')}</p>
            <ol className="analysis-ranking">
                {contributions.changes.map(({ index, grid, count }) => (
                    <li key={index}>
                        <button
                            className="table-inline-link" type="button"
                            aria-label={t('pages.analysis.pairedValue', {
                                label: labelFor(index), value: t('pages.analysis.sum', { amount: signedEnergy(grid, 3) }), count,
                            })}
                            onClick={event => onInspect(index, event.currentTarget)}
                        >
                            {labelFor(index)}
                        </button>
                        <span aria-hidden="true">{t('pages.analysis.pairs', { count })}</span>
                        <strong aria-hidden="true">{signedEnergy(grid, 3)} kWh</strong>
                    </li>
                ))}
            </ol>
            <p className="muted">{t('pages.analysis.remainder', { amount: signedEnergy(contributions.remainder, 3) })}</p>
        </div>
    )
}
