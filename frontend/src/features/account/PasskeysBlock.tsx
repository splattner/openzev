import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { passkeyRegisterBegin, passkeyRegisterComplete, removePasskey, renamePasskey } from '../../lib/api/auth'
import { apiErrorPayload, formatApiError, onAuthError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import { FormFieldError } from '../../components/FormFieldError'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { useFormErrors } from '../../components/useFormErrors'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import { createPasskey, isPasskeySupported, PasskeyCancelledError } from '../../lib/webauthn'
import type { Passkey } from '../../types/api'

interface Props {
    passkeys: Passkey[]
    /** Called with the recovery codes when this passkey was the first factor. */
    onRecoveryCodes: (codes: string[]) => void
    onRemove?: (passkey: Passkey, onConfirm: () => void) => void
}

/**
 * Passkeys: list, rename, remove, add. A user-verified passkey signs in on
 * its own — no password (ADR 0020) — so this is where a user opts in to that.
 * Spec 2026-09-two-factor-authentication.md §7.2.
 */
export function PasskeysBlock({ passkeys, onRecoveryCodes, onRemove }: Props) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()
    const { settings } = useAppSettings()
    const supported = isPasskeySupported()
    const { isImpersonating } = useAuth()

    // Undefined is closed. Null opens the form to add a passkey.
    const [target, setTarget] = useState<Passkey | null | undefined>(undefined)
    const [name, setName] = useState('')

    function refresh() {
        void queryClient.invalidateQueries({ queryKey: queryKeys.auth.mfa() })
    }

    const errors = useFormErrors()
    const save = useMutation({
        mutationFn: async ({ passkey, name }: { passkey: Passkey | null; name: string }) => {
            if (passkey) {
                await renamePasskey(passkey.id, name)
                return null
            }
            const options = await passkeyRegisterBegin()
            const credential = await createPasskey(options)
            return passkeyRegisterComplete(credential, name)
        },
        onSuccess: (result) => {
            setTarget(undefined)
            refresh()
            if (result) {
                if (result.recovery_codes.length > 0) onRecoveryCodes(result.recovery_codes)
                pushToast(t('account.passkeys.addedSuccess'), 'success')
            }
        },
        onError: (error, { passkey }) => {
            if (
                error instanceof PasskeyCancelledError
                || ['privileged_mfa_required', 'reauth_cancelled'].includes(String(apiErrorPayload(error)?.code))
            ) return
            errors.showApiError(error, t(passkey ? 'common.error' : 'account.passkeys.addFailed'), ['name'])
        },
    })

    const nameField = errors.field('name')

    function open(passkey: Passkey | null) {
        errors.reset()
        setName(passkey?.name ?? '')
        setTarget(passkey)
    }

    const removeMutation = useMutation({
        mutationFn: removePasskey,
        onSuccess: sessionEnded => {
            if (sessionEnded) return
            refresh()
            pushToast(t('account.passkeys.removedSuccess'), 'success')
        },
        onError: onAuthError((error) => pushToast(formatApiError(error, t('common.error')), 'error')),
    })

    return (
        <div className="mb-15">
            <strong>{t('account.passkeys.title')}</strong>
            <p className="muted">{t('account.passkeys.description')}</p>

            {passkeys.length > 0 && (
                <ul style={{ listStyle: 'none', padding: 0, margin: '0 0 1rem' }}>
                    {passkeys.map((passkey) => (
                        <li
                            key={passkey.id}
                            style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', flexWrap: 'wrap', padding: '0.5rem 0' }}
                        >
                            <div style={{ flex: '1 1 14rem' }}>
                                <strong>{passkey.name || t('account.passkeys.defaultName')}</strong>
                                <div className="muted">
                                    {t('account.passkeys.createdOn', { date: formatDateTime(passkey.created_at, settings) })}
                                    {' · '}
                                    {passkey.last_used_at
                                        ? t('account.passkeys.lastUsed', { date: formatDateTime(passkey.last_used_at, settings) })
                                        : t('account.passkeys.neverUsed')}
                                </div>
                            </div>
                            <button
                                type="button"
                                className="button button-secondary button-compact"
                                onClick={() => open(passkey)}
                            >
                                {t('account.passkeys.rename')}
                            </button>
                            <button
                                type="button"
                                className="button button-danger button-compact"
                                disabled={!onRemove || removeMutation.isPending}
                                onClick={() => onRemove?.(passkey, () => removeMutation.mutate(passkey.id))}
                            >
                                {t('account.mfa.remove')}
                            </button>
                        </li>
                    ))}
                </ul>
            )}

            {!supported ? (
                <p className="muted">{t('account.passkeys.unsupported')}</p>
            ) : (
                <button type="button" className="button button-primary" onClick={() => open(null)}>
                    {t('account.passkeys.add')}
                </button>
            )}

            <FormModal
                isOpen={!isImpersonating && target !== undefined}
                title={t(target ? 'account.passkeys.rename' : 'account.passkeys.add')}
                onClose={() => setTarget(undefined)}
                size="xs"
                saving={save.isPending}
            >
                <form id={errors.formId} className="page-stack" onSubmit={(event) => {
                    event.preventDefault()
                    if (target === undefined || save.isPending || isImpersonating) return
                    errors.reset()
                    save.mutate({ passkey: target, name: name.trim() || (target?.name ?? t('account.passkeys.defaultName')) })
                }}>
                    <label>
                        <span>{t('account.passkeys.nameLabel')}</span>
                        <input
                            type="text"
                            maxLength={100}
                            disabled={save.isPending}
                            placeholder={target ? undefined : t('account.passkeys.namePlaceholder')}
                            value={name}
                            onChange={(event) => { setName(event.target.value); errors.clearField('name') }}
                            {...nameField.controlProps}
                        />
                        <FormFieldError {...nameField} />
                    </label>
                    {errors.message && <Notice tone="error">{errors.message}</Notice>}
                    <FormModalFooter
                        onCancel={() => setTarget(undefined)}
                        isPending={save.isPending}
                        submitLabel={t(target ? 'common.save' : 'account.passkeys.continue')}
                        pendingLabel={t('common.loading')}
                    />
                </form>
            </FormModal>
        </div>
    )
}
