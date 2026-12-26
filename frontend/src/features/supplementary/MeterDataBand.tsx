import { useTranslation } from 'react-i18next'
import { MeteringDataLink } from './MeteringDataLink'

/**
 * Link to the grid operator's meter readings used for billing. Personal device data is displayed
 * separately.
 */
export function MeterDataBand({ meteringPointId }: { meteringPointId: string }) {
    const { t } = useTranslation()
    return (
        <div className="meter-data-band">
            <div className="card-title-block">
                <strong>{t('pages.myMeteringPoints.meterData.title')}</strong>
                <small className="muted">{t('pages.myMeteringPoints.meterData.hint')}</small>
            </div>
            <MeteringDataLink meteringPointId={meteringPointId} />
        </div>
    )
}
