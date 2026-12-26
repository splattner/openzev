import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCircleInfo } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import { formatPercent } from '../../lib/numbers'
import { grossRate, withheldReasonKey } from '../../lib/supplementary'
import type { GrossEnergy } from '../../types/api'

export function OwnSystemLegend() {
    const { t } = useTranslation()
    return (
        <p className="muted own-system-legend">
            <FontAwesomeIcon icon={faCircleInfo} fixedWidth aria-hidden="true" /> {t('supplementary.rateHint')}
        </p>
    )
}

/**
 * A net meter cannot determine self-sufficiency. Show a rate only when the participant's system
 * supplies enough data and identify the source.
 */
export function NetMeteredRate({ gross }: { gross: GrossEnergy | null | undefined }) {
    const { t } = useTranslation()
    const rate = grossRate(gross)
    if (rate === null) {
        const reasonKey = withheldReasonKey(gross)
        return <span title={reasonKey ? t(reasonKey) : undefined}>—</span>
    }
    return (
        <span title={t('supplementary.rateHint')} aria-label={`${formatPercent(rate)}: ${t('supplementary.rateHint')}`}>
            <FontAwesomeIcon icon={faCircleInfo} fixedWidth /> {formatPercent(rate)}
        </span>
    )
}
