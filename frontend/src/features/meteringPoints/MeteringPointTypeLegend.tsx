import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faTriangleExclamation } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import type { MeteringPoint } from '../../types/api'
import { METER_TYPE_ICON } from './MeteringPointRow'

const LEGEND_ORDER: MeteringPoint['meter_type'][] = ['consumption', 'production', 'bidirectional']

/** Name the icons in the current result. CSS follows the rendered warnings, including expanded rows. */
export function MeteringPointTypeLegend({ meteringPoints }: { meteringPoints: MeteringPoint[] }) {
  const { t } = useTranslation()
  const present = LEGEND_ORDER.filter((type) => meteringPoints.some((point) => point.meter_type === type))
  if (present.length === 0) return null
  return (
    <ul className="metering-type-legend muted" aria-label={t('pages.meteringPoints.typeLegend')}>
      {present.map((type) => (
        <li key={type}>
          <span className="metering-point-type" aria-hidden="true">
            <FontAwesomeIcon icon={METER_TYPE_ICON[type]} fixedWidth />
          </span>
          {t(`pages.meteringPoints.meterTypes.${type}`)}
        </li>
      ))}
      <li className="metering-warning-key">
        <FontAwesomeIcon icon={faTriangleExclamation} fixedWidth aria-hidden="true" />
        {t('common.needsAttention')}
      </li>
    </ul>
  )
}
