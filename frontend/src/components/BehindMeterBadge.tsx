import { useTranslation } from 'react-i18next'
import type { behindMeterHintKey } from '../lib/supplementary'
import { Badge } from './Badge'

/**
 * Marks a participant with generation behind the meter (surplus / net metering);
 * the hint is the tooltip and included in the accessible text — see
 * docs/specs/2026-09-behind-the-meter-generation.md §7.5.
 */
export function BehindMeterBadge({ hintKey }: { hintKey: ReturnType<typeof behindMeterHintKey> }) {
    const { t } = useTranslation()
    const label = t('behindMeter.badge')
    const hint = t(hintKey)
    return (
        <Badge tone="tag" title={hint}>
            {label}<span className="visually-hidden">. {hint}</span>
        </Badge>
    )
}
