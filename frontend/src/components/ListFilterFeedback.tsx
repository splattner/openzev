import { faArrowRight, faFilterCircleXmark } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { useTranslation } from 'react-i18next'
import { EmptyState } from './EmptyState'

type ResetProps = {
    clearLabelKey: string
    onClear: () => void
}

type FilterSummaryProps = ResetProps & {
    countKey: string
    /** null when unfiltered. Zero is announced while NoMatches provides the reset. */
    shown: number | null
    total: number
}

export function FilterSummary({ countKey, shown, total, clearLabelKey, onClear }: FilterSummaryProps) {
    const { t } = useTranslation()
    return (
        <div className={shown ? 'list-filter-summary' : 'visually-hidden'}>
            <span role="status" aria-atomic="true">{shown !== null && t(countKey, { shown, total })}</span>
            {!!shown && (
                <button type="button" className="button button-ghost button-compact" onClick={onClear}>
                    <FontAwesomeIcon icon={faFilterCircleXmark} fixedWidth aria-hidden="true" />
                    {t(clearLabelKey)}
                </button>
            )}
        </div>
    )
}

type NoMatchesProps = ResetProps & {
    titleKey: string
    descriptionKey: string
    /** Offer the narrower reset only if the retained search will return records. */
    showMatches?: { labelKey: string; onClick: () => void }
}

export function NoMatches({ titleKey, descriptionKey, clearLabelKey, onClear, showMatches }: NoMatchesProps) {
    return (
        <EmptyState
            titleKey={titleKey}
            descriptionKey={showMatches ? 'common.matchesOutsideFilters' : descriptionKey}
            actions={[
                ...(showMatches ? [{ ...showMatches, icon: faArrowRight }] : []),
                { labelKey: clearLabelKey, icon: faFilterCircleXmark, onClick: onClear, variant: 'secondary' },
            ]}
        />
    )
}
