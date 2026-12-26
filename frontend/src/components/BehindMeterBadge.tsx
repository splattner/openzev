import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCircleInfo } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import type { behindMeterHintKey } from '../lib/supplementary'
import { Badge } from './Badge'

/**
 * Marks a participant with generation behind the meter (surplus / net metering);
 * the hint is the tooltip and part of the accessible label — see
 * docs/specs/2026-09-behind-the-meter-generation.md §7.5.
 */
export function BehindMeterBadge({ hintKey }: { hintKey: ReturnType<typeof behindMeterHintKey> }) {
    const { t } = useTranslation()
    const label = t('behindMeter.badge')
    const hint = t(hintKey)
    return (
        <Badge tone="tag" title={hint} aria-label={`${label}: ${hint}`}>
            <FontAwesomeIcon icon={faCircleInfo} fixedWidth />
            {label}
        </Badge>
    )
}
