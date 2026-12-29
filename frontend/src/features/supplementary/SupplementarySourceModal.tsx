import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCheck } from '@fortawesome/free-solid-svg-icons'
import { useRef, useState, type ReactNode } from 'react'
import { onlineManager, useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { FormModal } from '../../components/FormModal'
import { FormModalCancelButton } from '../../components/FormModalFooter'
import { allowNavigation } from '../../components/useDraftGuard'
import { createSupplementarySource, updateSupplementarySource } from '../../lib/api/supplementary'
import { formatApiError, apiErrorPayload, translateApiError } from '../../lib/api/errors'
import { invalidateSourceQueries } from '../../lib/supplementary'
import { useToast } from '../../lib/toast'
import type { EligibleMeteringPoint, SupplementarySource, SupplementarySourceInput, SupplementarySourceUpdate } from '../../types/api'
import { PushEndpoints, PushTokenPanel } from './PushTokenPanel'
import { Notice } from '../../components/Notice'

/** What a source can be connected for. Forecast is not offered yet. */
export type ConnectCapability = 'history' | 'live'

/** Whose source it is: a participant's own meter, a ZEV-operated meter (manager) or the grid connection point (manager). */
export type ConnectHolder = 'participant' | 'zev' | 'connection-point'

type ProviderChoice = 'existing' | 'solar_manager' | 'push'

interface Props {
    holder?: ConnectHolder
    /** The metering point; absent for the grid connection point. */
    point?: Pick<EligibleMeteringPoint, 'metering_point' | 'meter_id' | 'zev'>
    /** The ZEV, for the connection point. */
    zevId?: string
    /** Replaces the form if the target becomes unavailable before submission. */
    unavailable?: ReactNode
    /** What the point offers and does not have yet; a ZEV-operated meter and the connection point only offer live. */
    available?: ConnectCapability[]
    /** Preselected, when opened from one row's Connect. */
    initial?: ConnectCapability[]
    /** The visible sources, to find the point's push source that could take the missing capability. */
    sources?: SupplementarySource[]
    onClose: () => void
    /** Called as the dialog closes after a source was created or extended, so the host can open it. */
    onConnected?: (source: SupplementarySource) => void
}

type FieldErrors = Partial<Record<(typeof FIELD_KEYS)[number], string>>

const FIELD_KEYS = ['external_id', 'api_key', 'consent', 'provider'] as const
/** Fields without an input of their own: their message goes to the banner. */
const BANNER_KEYS = ['provides_live', 'provides_history', 'held_by', 'target', 'zev', 'metering_point'] as const

const ZEV_HELD: ConnectHolder[] = ['zev', 'connection-point']

const CONSENT_ITEMS: Record<ConnectCapability, string[]> = {
    history: ['stored', 'visible', 'notBilling', 'revoke'],
    live: ['liveVisible', 'liveNotBilling', 'liveRevoke'],
}

/** Which Solar Manager hint to show for the chosen capabilities (it is polled for live, synced for history). */
export function solarHintKey(history: boolean, live: boolean): 'solar_manager' | 'solar_manager_live' | 'solar_manager_both' {
    if (history && live) return 'solar_manager_both'
    return live ? 'solar_manager_live' : 'solar_manager'
}

/** The first message of a field error, whether the API sent a list or a string. */
function firstMessage(body: Record<string, unknown> | null | undefined, key: string): string | undefined {
    const value = body?.[key]
    const first = Array.isArray(value) ? value[0] : value
    return typeof first === 'string' ? first : undefined
}

/**
 * Create one source for the selected capabilities. Participants consent to the selected uses.
 * Managers confirm setup for community meters and the grid connection.
 *
 * Clear the write-only API key on success. Show a new push token once. Existing push sources
 * show only their endpoints.
 */
export function SupplementarySourceModal({ holder = 'participant', point, zevId, unavailable, available, initial, sources, onClose: close, onConnected }: Props) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()

    const zevHeld = ZEV_HELD.includes(holder)
    const offered: ConnectCapability[] = zevHeld ? ['live'] : available?.length ? available : ['history']
    const [chosen, setChosen] = useState<ConnectCapability[]>(() => (zevHeld ? ['live'] : (initial?.length ? initial : offered)))
    const [step, setStep] = useState<'what' | 'how'>(offered.length > 1 ? 'what' : 'how')
    const [provider, setProvider] = useState<ProviderChoice | null>(null)
    const [label, setLabel] = useState('')
    const [externalId, setExternalId] = useState('')
    const [apiKey, setApiKey] = useState('')
    const [consent, setConsent] = useState(false)
    const [errors, setErrors] = useState<FieldErrors>({})
    const [formError, setFormError] = useState<string | null>(null)
    const savedNavigation = useRef(false)
    function finish(source: SupplementarySource) {
        close()
        allowNavigation(savedNavigation, () => onConnected?.(source))
    }

    const history = chosen.includes('history')
    const live = chosen.includes('live')
    const existing =
        holder === 'participant' && point
            ? sources?.find((s) => s.metering_point === point.metering_point && s.provider === 'push' && s.enabled && s.held_by === 'participant')
            : undefined
    // Both providers can provide history, live or both. A ZEV-operated meter and the connection point are
    // push only: a Solar Manager key is the participant's own account, never a manager's.
    const providers: ProviderChoice[] = zevHeld
        ? ['push']
        : [...(existing && chosen.length ? (['existing'] as const) : []), 'solar_manager', 'push']
    const chosenProvider: ProviderChoice = provider && providers.includes(provider) ? provider : providers[0]
    const useExisting = chosenProvider === 'existing'
    const needsCredentials = chosenProvider === 'solar_manager'

    function toggle(capability: ConnectCapability) {
        setChosen((current) => (current.includes(capability) ? current.filter((c) => c !== capability) : [...current, capability]))
    }

    function createPayload(): SupplementarySourceInput {
        const base = { label: label.trim() || undefined, consent }
        if (holder === 'connection-point') {
            return { ...base, provider: 'push', provides_history: false, provides_live: true, target: 'connection_point', held_by: 'zev', zev: zevId }
        }
        if (holder === 'zev') {
            return { ...base, provider: 'push', provides_history: false, provides_live: true, metering_point: point?.metering_point, target: 'metering_point', held_by: 'zev', zev: point?.zev }
        }
        return {
            ...base,
            metering_point: point?.metering_point,
            target: 'metering_point',
            held_by: 'participant',
            provider: chosenProvider === 'solar_manager' ? 'solar_manager' : 'push',
            provides_history: history,
            provides_live: live,
            external_id: needsCredentials ? externalId.trim() : undefined,
            api_key: needsCredentials ? apiKey.trim() : undefined,
        }
    }

    function showErrors(error: unknown) {
        const body = apiErrorPayload(error)
        const translated = translateApiError(body, t)
        if (translated) {
            setErrors({})
            setFormError(translated)
            return
        }
        const next: FieldErrors = {}
        for (const key of FIELD_KEYS) {
            const message = firstMessage(body, key)
            if (message) next[key] = message
        }
        const banner = BANNER_KEYS.map((key) => firstMessage(body, key)).filter((message): message is string => !!message)
        setErrors(next)
        setFormError(banner.length ? banner.join(' ') : Object.keys(next).length ? null : formatApiError(error, t('common.error')))
    }

    const create = useMutation({
        mutationFn: () => createSupplementarySource(createPayload()),
        onSuccess: () => invalidateSourceQueries(queryClient),
        onError: showErrors,
    })

    // The point's own push source takes the new capability: no new token, the same one keeps working.
    const extend = useMutation({
        mutationFn: () => {
            const update: SupplementarySourceUpdate = { consent }
            if (history) update.provides_history = true
            if (live) update.provides_live = true
            return updateSupplementarySource(existing!.id, update)
        },
        onSuccess: () => invalidateSourceQueries(queryClient),
        onError: showErrors,
    })

    function submit() {
        if (useExisting) return extend.mutate()
        create.mutate(undefined, {
            onSuccess: created => {
                setApiKey('')
                if (created.push_token) return
                const liveOnly = created.provides_live && !created.provides_history
                pushToast(t(liveOnly ? (created.provider === 'solar_manager' ? 'supplementary.modal.liveConnectedPull' : 'supplementary.modal.liveConnected') : 'supplementary.modal.connected'), 'success')
                finish(created)
            },
        })
    }

    const created = create.data
    const reused = extend.data
    const completed = created?.push_token ? created : reused
    const onClose = () => completed ? finish(completed) : close()
    const pending = create.isPending || extend.isPending
    // The source is saved, but closing the dialog loses the only copy of a new token.
    const tokenPrompt = created?.push_token ? {
        title: t('supplementary.push.closeTitle'),
        message: t('supplementary.push.shownOnceBody'),
        confirmText: t('common.close'),
        cancelText: t('supplementary.push.keepOpen'),
    } : undefined
    // The unavailable notice replaces the controls, but Back still discards the manager's draft.
    const dirty = completed ? Boolean(tokenPrompt) : zevHeld ? Boolean(label || consent) : undefined
    // Completing the wizard also dismisses any pending discard prompt and its blocked navigation.
    const wrap = (title: string, body: ReactNode) => (
        <FormModal
            key={completed ? 'complete' : 'edit'}
            isOpen size="md" title={title} onClose={onClose} saving={pending}
            dirty={dirty} discardPrompt={tokenPrompt} navigationBypassRef={savedNavigation}
        >
            {body}
        </FormModal>
    )

    if (created?.push_token) {
        return wrap(
            t('supplementary.modal.pushReadyTitle'),
            <div className="page-stack">
                <PushTokenPanel token={created.push_token} capabilities={{ history: created.provides_history, live: created.provides_live }} />
                <div className="dialog-actions">
                    <button type="button" className="button button-primary" onClick={onClose}>
                        <FontAwesomeIcon icon={faCheck} fixedWidth />
                        {t('common.done')}
                    </button>
                </div>
            </div>,
        )
    }
    if (reused) {
        return wrap(
            t('supplementary.modal.existingReadyTitle'),
            <div style={{ display: 'grid', gap: '0.75rem' }}>
                <p className="m-0">{t('supplementary.modal.existingReadyBody', { token: `ozs_${reused.push_token_prefix}_…` })}</p>
                <PushEndpoints capabilities={{ history: reused.provides_history, live: reused.provides_live }} />
                <div className="dialog-actions">
                    <button type="button" className="button button-primary" onClick={onClose}>
                        {t('common.close')}
                    </button>
                </div>
            </div>,
        )
    }

    const title =
        holder === 'connection-point'
            ? t('supplementary.modal.connectionTitle')
            : t(holder === 'zev' ? 'supplementary.modal.zevLiveTitle' : 'supplementary.modal.title', { meter: point?.meter_id })

    if (unavailable && !pending) return wrap(title, unavailable)

    if (step === 'what') {
        return wrap(
            title,
            <form
                className="form-grid"
                onSubmit={(event) => {
                    event.preventDefault()
                    setStep('how')
                }}
            >
                <fieldset className="grid-span-full" style={{ border: 0, padding: 0, margin: 0, display: 'grid', gap: '0.5rem' }}>
                    <legend>{t('supplementary.modal.what')}</legend>
                    {offered.map((capability) => (
                        <label key={capability} className="checkbox-row">
                            <input type="checkbox" name="supplementary-capability" checked={chosen.includes(capability)} onChange={() => toggle(capability)} />
                            <span className="checkbox-row-text">
                                <strong>{t(`supplementary.capability.${capability}`)}</strong>
                                <small className="muted">
                                    {t(`supplementary.modal.capabilityHint.${capability}`)}
                                </small>
                            </span>
                        </label>
                    ))}
                </fieldset>
                <div className="dialog-actions grid-span-full mt-1">
                    <FormModalCancelButton onCancel={onClose} />
                    <button className="button button-primary" type="submit" disabled={chosen.length === 0}>
                        {t('supplementary.modal.next')}
                    </button>
                </div>
            </form>,
        )
    }

    const consentKeys = (['history', 'live'] as const).filter((capability) => chosen.includes(capability)).flatMap((capability) => CONSENT_ITEMS[capability])
    const agreeKey = zevHeld
        ? 'supplementary.consent.zevAgree'
        : history && live ? 'supplementary.consent.bothAgree' : live ? 'supplementary.consent.liveAgree' : 'supplementary.consent.agree'
    const ready = consent && chosen.length > 0 && (!needsCredentials || (externalId.trim() !== '' && apiKey.trim() !== ''))

    return wrap(
        title,
        <form
            className="form-grid"
            onSubmit={(event) => {
                event.preventDefault()
                if (pending || !ready) return
                if (!onlineManager.isOnline()) return setFormError(t('common.offlineSave'))
                setErrors({})
                setFormError(null)
                submit()
            }}
        >
            {zevHeld && (
                <p className="muted grid-span-full m-0">
                    {t(holder === 'connection-point' ? 'supplementary.modal.connectionHint' : 'supplementary.modal.livePushHint')}
                </p>
            )}
            {!zevHeld && (
                <fieldset className="grid-span-full" style={{ border: 0, padding: 0, margin: 0, display: 'grid', gap: '0.5rem' }}>
                    <legend>{t('supplementary.modal.provider')}</legend>
                    {providers.map((choice) => (
                        <label key={choice} style={{ display: 'flex', gap: '0.6rem', alignItems: 'flex-start' }}>
                            <input disabled={pending} type="radio" name="supplementary-provider" checked={chosenProvider === choice} onChange={() => setProvider(choice)} />
                            <span>
                                <strong>{choice === 'existing' ? t('supplementary.modal.existingPush') : t(`supplementary.provider.${choice}`)}</strong>
                                <small className="muted" style={{ display: 'block' }}>
                                    {choice === 'existing'
                                        ? t('supplementary.modal.existingPushHint')
                                        : t(`supplementary.modal.providerHint.${choice === 'solar_manager' ? solarHintKey(history, live) : history ? 'push' : 'push_live'}`)}
                                </small>
                            </span>
                        </label>
                    ))}
                    {errors.provider && <small className="field-error">{errors.provider}</small>}
                </fieldset>
            )}

            {needsCredentials && (
                <>
                    <label>
                        <span>{t('supplementary.modal.smId')}</span>
                        <input disabled={pending} type="text" value={externalId} onChange={(event) => setExternalId(event.target.value)} autoComplete="off" maxLength={24} required />
                        <span className="field-messages">
                            <small className="muted">{t('supplementary.modal.smIdHint')}</small>
                            {errors.external_id && <small className="field-error">{errors.external_id}</small>}
                        </span>
                    </label>
                    <label>
                        <span>{t('supplementary.modal.apiKey')}</span>
                        <input disabled={pending} type="password" value={apiKey} onChange={(event) => setApiKey(event.target.value)} autoComplete="new-password" spellCheck={false} required />
                        <span className="field-messages">
                            <small className="muted">{t('supplementary.modal.apiKeyHint')}</small>
                            {errors.api_key && <small className="field-error">{errors.api_key}</small>}
                        </span>
                    </label>
                </>
            )}

            {!useExisting && (
                <label className="grid-span-full">
                    <span>{t('supplementary.modal.label')}</span>
                    <input disabled={pending} type="text" value={label} onChange={(event) => setLabel(event.target.value)} maxLength={100} />
                </label>
            )}

            <div className="grid-span-full" style={{ display: 'grid', gap: '0.5rem' }}>
                <strong>{t(zevHeld ? 'supplementary.consent.zevTitle' : 'supplementary.consent.title')}</strong>
                <ul className="muted" style={{ margin: 0, paddingLeft: '1.25rem' }}>
                    {zevHeld ? (
                        <>
                            <li>{t('supplementary.consent.zevHeld')}</li>
                            {holder === 'connection-point' && <li>{t('supplementary.consent.connectionPoint')}</li>}
                            <li>{t('supplementary.consent.liveNotBilling')}</li>
                            <li>{t('supplementary.consent.zevRevoke')}</li>
                        </>
                    ) : (
                        consentKeys.map((key) => <li key={key}>{t(`supplementary.consent.${key}`)}</li>)
                    )}
                </ul>
                <label className="checkbox-row">
                    <input disabled={pending} type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                    <span>{t(agreeKey)}</span>
                </label>
                {errors.consent && <small className="field-error">{errors.consent}</small>}
            </div>

            {formError && (
                <div className="grid-span-full">
                    <Notice tone="error">{formError}</Notice>
                </div>
            )}

            {!consent && <small className="muted grid-span-full">{t('supplementary.modal.needsConsent')}</small>}

            <div className="dialog-actions grid-span-full mt-1">
                <FormModalCancelButton onCancel={onClose} disabled={pending} />
                {offered.length > 1 && (
                    <button type="button" className="button button-secondary" disabled={pending} onClick={() => setStep('what')}>
                        {t('supplementary.modal.back')}
                    </button>
                )}
                <button className="button button-primary" type="submit" disabled={pending || !ready}>
                    {pending ? t('common.saving') : t('supplementary.modal.connect')}
                </button>
            </div>
        </form>,
    )
}
