import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { FormModal } from '../../components/FormModal'
import { FormModalCancelButton } from '../../components/FormModalFooter'
import { apiErrorPayload, formatApiError } from '../../lib/api/errors'
import { createSupplementarySource, updateSupplementarySource } from '../../lib/api/supplementary'
import { useCommunityAccess } from '../../lib/communityAccess'
import { useOptionalManagedZev } from '../../lib/managedZev'
import { invalidateSourceQueries } from '../../lib/supplementary'
import { useToast } from '../../lib/toast'
import type { ConnectHolder } from './SupplementarySourceModal'
import type { EligibleMeteringPoint, SupplementarySource } from '../../types/api'
import { Notice } from '../../components/Notice'

interface Props {
    holder: Extract<ConnectHolder, 'participant' | 'zev'>
    point: Pick<EligibleMeteringPoint, 'metering_point' | 'meter_id' | 'zev'>
    /** The visible sources: a holder's Solar Manager connection on this meter can provide the forecast too. */
    sources?: SupplementarySource[]
    onClose: () => void
    /** Called once the forecast source exists, so the host can open it. */
    onConnected?: (source: SupplementarySource) => void
    /** A host that already is a dialog draws the flow in its own frame instead of opening a second one. */
    frame?: (title: string, body: ReactNode) => ReactNode
}

/** What the server says when the plant has no roof planes or its building no location (SPEC-2026-live-energy-data §5). */
const SETUP_MISSING = /^Add the roof planes/

/** The first message under any of the keys the API may put a forecast problem on. */
function firstProblem(error: unknown): string | undefined {
    const body = apiErrorPayload(error)
    for (const key of ['provides_forecast', 'consent', 'metering_point', 'provider', 'held_by', 'detail']) {
        const value = body?.[key]
        const first = Array.isArray(value) ? value[0] : value
        if (typeof first === 'string') return first
    }
    return undefined
}

/**
 * Connect the free forecast.solar forecast to a producing metering point. There is nothing to sign in
 * to and nothing personal to consent to: only the plant's roof planes and the building's location,
 * rounded to about a kilometre, leave the instance. A plant without planes or location is refused
 * by the server with a message that says what to add first.
 */
export function ForecastConnectDialog({ holder, point, sources, onClose, onConnected, frame }: Props) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()
    const [error, setError] = useState<string | null>(null)
    const [consent, setConsent] = useState(false)
    // Who adds the roof planes and the building's location is decided by the user's rights in the plant's community,
    // not by who holds the source: a manager who connects their own plant can set them up, a participant must ask.
    const { canManage } = useCommunityAccess()
    const managedZevId = useOptionalManagedZev()?.selectedZevId
    const canSetUp = canManage && (!managedZevId || managedZevId === point.zev)

    // A holder's Solar Manager connection that still works can read its own forecast with the stored key.
    const existing =
        holder === 'participant'
            ? sources?.find(
                  (source) =>
                      source.metering_point === point.metering_point && source.provider === 'solar_manager' && source.held_by === 'participant' &&
                      source.enabled && source.has_credential && source.status !== 'reconnect_required' && !source.provides_forecast,
              )
            : undefined
    const [choice, setChoice] = useState<'solar_manager' | 'forecast_solar'>('solar_manager')
    const useExisting = !!existing && choice === 'solar_manager'

    const connect = useMutation({
        mutationFn: () =>
            useExisting
                ? updateSupplementarySource(existing.id, { provides_forecast: true, consent: true })
                : createSupplementarySource({
                provider: 'forecast_solar',
                metering_point: point.metering_point,
                provides_history: false,
                provides_live: false,
                provides_forecast: true,
                target: 'metering_point',
                held_by: holder,
                zev: holder === 'zev' ? point.zev : undefined,
                consent: false,
            }),
        onSuccess: (saved) => {
            pushToast(t(useExisting ? 'supplementary.forecast.alsoUseDone' : 'supplementary.forecast.connected'), 'success')
            invalidateSourceQueries(queryClient)
            onClose()
            onConnected?.(saved)
        },
        onError: (failure) => {
            const problem = firstProblem(failure)
            // The server's answer is English; this refusal has a translated text that says who adds what.
            setError(problem && SETUP_MISSING.test(problem)
                ? t(canSetUp ? 'supplementary.forecast.setupMissingManager' : 'supplementary.forecast.setupMissingParticipant')
                : problem ?? formatApiError(failure, t('common.error')))
        },
    })

    const title = t('supplementary.forecast.connectTitle', { meter: point.meter_id })
    const body = (
        <div className="dialog-stack">
            {existing && (
                <fieldset className="dialog-fieldset">
                    <legend className="muted">{t('supplementary.forecast.source')}</legend>
                    <label className="actions-row">
                        <input type="radio" name="forecast-source" checked={choice === 'solar_manager'} onChange={() => setChoice('solar_manager')} />
                        <span>{t('supplementary.forecast.choiceSolarManager')}</span>
                    </label>
                    <label className="actions-row">
                        <input type="radio" name="forecast-source" checked={choice === 'forecast_solar'} onChange={() => setChoice('forecast_solar')} />
                        <span>{t('supplementary.forecast.choiceForecastSolar')}</span>
                    </label>
                </fieldset>
            )}
            {useExisting ? (
                <>
                    <p className="m-0">{t('supplementary.forecast.confirm.alsoMessage')}</p>
                    <label className="checkbox-row">
                        <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                        <span>{t('supplementary.forecast.consentAgree')}</span>
                    </label>
                </>
            ) : (
                <>
                    <p className="m-0">{t('supplementary.forecast.intro')}</p>
                    <p className="muted m-0">{t('supplementary.forecast.privacy')}</p>
                    <p className="muted m-0">{t(canSetUp ? 'supplementary.forecast.needsManager' : 'supplementary.forecast.needsParticipant')}</p>
                    {canSetUp && (
                        <div className="actions-row">
                            <Link className="button button-secondary" to={`/metering/points?search=${encodeURIComponent(point.meter_id)}`} onClick={onClose}>
                                {t('supplementary.forecast.setUp')}
                            </Link>
                        </div>
                    )}
                    {holder === 'participant' && !existing && <p className="muted m-0">{t('supplementary.forecast.solarManagerHint')}</p>}
                </>
            )}
            {error && <Notice tone="error">{error}</Notice>}
            <div className="actions-row actions-row-wrap">
                <FormModalCancelButton onCancel={onClose} disabled={connect.isPending} />
                <button type="button" className="button button-primary" disabled={connect.isPending || (useExisting && !consent)} onClick={() => connect.mutate()}>
                    {connect.isPending ? t('common.saving') : t('supplementary.forecast.connect')}
                </button>
            </div>
        </div>
    )
    if (frame) return <>{frame(title, body)}</>
    return (
        <FormModal isOpen size="md" title={title} onClose={onClose}>
            {body}
        </FormModal>
    )
}
