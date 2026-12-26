import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { FormModal } from '../../components/FormModal'
import { FormModalCancelButton } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { useAuth } from '../../lib/auth'
import type { EligibleMeteringPoint, SourceCapability, SupplementarySource, ZevEligibleSources } from '../../types/api'
import { CapabilityRows } from './CapabilityRows'
import { ForecastConnectDialog } from './ForecastConnectDialog'
import { SupplementarySourceModal } from './SupplementarySourceModal'

const CONNECTION_POINT = 'connection-point'
const ZEV_CAPABILITIES: SourceCapability[] = ['live', 'forecast']

type ConnectionFlow =
    | { kind: 'connection-point' }
    | { kind: 'live' | 'forecast'; point: Pick<EligibleMeteringPoint, 'metering_point' | 'meter_id' | 'zev'> }

interface Props {
    zevId: string
    targets: ReturnType<typeof connectableTargets>
    sources: SupplementarySource[] | undefined
    onClose: () => void
    onOpenSource: (source: SupplementarySource) => void
}

/** What a manager can still connect for the community: a meter nobody holds (live, forecast) or the grid connection point. */
export function connectableTargets(eligibility: ZevEligibleSources | undefined) {
    const meters = (eligibility?.metering_points ?? [])
        .map((entry) => ({ ...entry, missing: ZEV_CAPABILITIES.filter((capability) => entry.eligible_capabilities.includes(capability) && entry.sources[capability] === null) }))
        .filter((entry) => entry.missing.length > 0)
    const connection = !!eligibility?.connection_point.available && !eligibility.connection_point.source
    return { meters, connection, any: meters.length > 0 || connection }
}

/**
 * Connect a source for the community: choose what it reports on (a meter nobody holds personally, or the grid
 * connection point), then connect each thing that meter can provide. A participant's own meters are connected by the
 * participant, on My metering points. The connect flows are the ones the metering-point page used to open.
 */
export function ZevConnectDialog({ zevId, targets, sources, onClose, onOpenSource }: Props) {
    const { t } = useTranslation()
    const { isImpersonating } = useAuth()
    function open(source: SupplementarySource) {
        onClose()
        onOpenSource(source)
    }
    const [choice, setChoice] = useState('')
    const single = targets.meters.length + Number(targets.connection) === 1
    const available = choice === CONNECTION_POINT
        ? targets.connection
        : targets.meters.some(candidate => candidate.metering_point === choice)
    const target = single ? (targets.connection ? CONNECTION_POINT : targets.meters[0].metering_point)
        : available ? choice : ''
    // Only the picker follows the available targets. A refresh must never redirect consent
    // to another meter or unmount the token screen when the new source takes the last slot.
    const [flow, setFlow] = useState<ConnectionFlow | null>(null)
    if (flow) {
        const stillAvailable = flow.kind === 'connection-point' ? targets.connection : targets.meters.some(candidate =>
            candidate.metering_point === flow.point.metering_point && candidate.missing.includes(flow.kind),
        )
        const back = () => setFlow(null)
        const dialogProps = {
            onClose: back,
            onConnected: open,
            unavailable: !stillAvailable && (
                <div className="dialog-stack">
                    <Notice tone="warning" role="alert">{t('supplementary.zev.targetUnavailable')}</Notice>
                    <div className="dialog-actions">
                        <FormModalCancelButton autoFocus onCancel={back} label={t('supplementary.modal.back')} />
                    </div>
                </div>
            ),
        }
        if (flow.kind === 'connection-point') {
            return <SupplementarySourceModal holder="connection-point" zevId={zevId} {...dialogProps} />
        }
        return flow.kind === 'forecast'
            ? <ForecastConnectDialog holder="zev" point={flow.point} {...dialogProps} />
            : <SupplementarySourceModal holder="zev" point={flow.point} {...dialogProps} />
    }

    const meter = targets.meters.find((entry) => entry.metering_point === target)
    return (
        <FormModal isOpen size="md" title={t('supplementary.zev.connectTitle')} onClose={onClose}>
            <div className="dialog-stack">
                {isImpersonating && targets.any && <Notice tone="warning">{t('account.impersonationRestrictions')}</Notice>}
                {!targets.any ? (
                    <p className="muted m-0">{t('supplementary.zev.nothingToConnect')}</p>
                ) : single ? (
                    <strong>{meter?.meter_id ?? t('live.points.connection')}</strong>
                ) : (
                    <label>
                        <span>{t('supplementary.zev.target')}</span>
                        <select value={target} onChange={(event) => setChoice(event.target.value)}>
                            {!target && <option value="">{t('supplementary.zev.pickTarget')}</option>}
                            {targets.connection && <option value={CONNECTION_POINT}>{t('live.points.connection')}</option>}
                            {targets.meters.map((candidate) => (
                                <option key={candidate.metering_point} value={candidate.metering_point}>
                                    {candidate.meter_id} · {candidate.missing.map((capability) => t(`supplementary.capability.${capability}`)).join(', ')}
                                </option>
                            ))}
                        </select>
                    </label>
                )}
                {targets.any && !target && <p className="muted m-0">{t('supplementary.zev.pickHint')}</p>}
                {target === CONNECTION_POINT && (
                    <>
                        <p className="muted m-0">{t('supplementary.connection.description')}</p>
                        <div className="actions-row actions-row-wrap">
                            <button
                                type="button"
                                className="button button-primary"
                                disabled={isImpersonating}
                                onClick={() => setFlow({ kind: 'connection-point' })}
                            >
                                {t('supplementary.connection.connect')}
                            </button>
                        </div>
                    </>
                )}
                {meter && (
                    <CapabilityRows
                        meteringPointId={meter.metering_point}
                        capabilities={meter.missing}
                        sources={sources}
                        zevHeld
                        onOpenSource={open}
                        onConnect={(capability) => setFlow({
                            kind: capability === 'forecast' ? 'forecast' : 'live',
                            point: { metering_point: meter.metering_point, meter_id: meter.meter_id, zev: zevId },
                        })}
                    />
                )}
                <div className="actions-row actions-row-wrap">
                    <FormModalCancelButton onCancel={onClose} />
                </div>
            </div>
        </FormModal>
    )
}
