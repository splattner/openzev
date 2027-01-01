import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { fetchMfaStatus, regenerateRecoveryCodes } from '../../lib/api/auth'
import { formatApiError, onAuthError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import { useToast } from '../../lib/toast'
import type { MfaStatus, Passkey } from '../../types/api'
import { Notice, QueryErrorNotice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { PasskeysBlock } from './PasskeysBlock'
import { RecoveryCodesNotice } from './RecoveryCodesNotice'
import { TotpBlock } from './TotpBlock'

interface Props {
    readOnly: boolean
    onRemoveTotp: (onConfirm: () => void, last: boolean) => void
    onRemovePasskey: (passkey: Passkey, onConfirm: () => void, last: boolean) => void
    onRegenerateCodes: (onConfirm: () => void) => void
}

/**
 * The account page's second-factor card: passkeys, authenticator app and
 * recovery codes together, because recovery codes belong to the account, not
 * to one factor. Spec 2026-09-two-factor-authentication.md §7.2.
 */
export function TwoFactorSection({ readOnly, onRemoveTotp, onRemovePasskey, onRegenerateCodes }: Props) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()
    const { settings } = useAppSettings()
    // Held in component state only; the backend never returns them twice.
    const [freshCodes, setFreshCodes] = useState<string[] | null>(null)

    const statusQuery = useQuery({ queryKey: queryKeys.auth.mfa(), queryFn: fetchMfaStatus })

    const regenerateMutation = useMutation({
        mutationFn: regenerateRecoveryCodes,
        onSuccess: ({ recovery_codes }) => {
            setFreshCodes(recovery_codes)
            const queryKey = queryKeys.auth.mfa()
            queryClient.setQueryData<MfaStatus>(queryKey, (status) => status && ({
                ...status,
                has_legacy_recovery_codes: false,
                recovery_codes_remaining: recovery_codes.length,
            }))
            void queryClient.invalidateQueries({ queryKey })
        },
        onError: onAuthError((error) => pushToast(formatApiError(error, t('common.error')), 'error')),
    })

    if (!statusQuery.data) {
        return (
            <div className="card">
                <h2>{t('account.mfa.section')}</h2>
                {statusQuery.isError ? (
                    <QueryErrorNotice query={statusQuery} messageKey="account.mfa.loadError" />
                ) : (
                    <PageSkeleton variant="lines" />
                )}
            </div>
        )
    }

    const status = statusQuery.data
    const factors = Number(Boolean(status.totp?.confirmed_at)) + status.passkeys.length
    const protectedAccount = factors > 0
    const keepLast = status.required && factors === 1

    return (
        <fieldset className="dialog-fieldset" disabled={readOnly}>
            <div className="card">
                <h2>{t('account.mfa.section')}</h2>

                {statusQuery.isRefetchError && <QueryErrorNotice query={statusQuery} messageKey="account.mfa.loadError" />}
                {status.required && !protectedAccount && (
                    <div className="warning-banner mb-1" role="status">
                        {status.grace_until
                            ? t('account.mfa.requiredUntil', { date: formatDateTime(status.grace_until, settings) })
                            : t('account.mfa.required')}
                    </div>
                )}

                {freshCodes && <RecoveryCodesNotice codes={freshCodes} onDismiss={() => setFreshCodes(null)} />}

                {keepLast && <p className="muted">{t('account.mfa.keepLast')}</p>}
                <PasskeysBlock
                    passkeys={status.passkeys}
                    onRecoveryCodes={setFreshCodes}
                    onRemove={keepLast ? undefined : (key, remove) => onRemovePasskey(key, remove, factors === 1)}
                />
                <TotpBlock
                    device={status.totp}
                    onRecoveryCodes={setFreshCodes}
                    onRemove={keepLast ? undefined : remove => onRemoveTotp(remove, factors === 1)}
                />

                {protectedAccount && (
                    <div style={{ borderTop: '1px solid var(--border)', paddingTop: '1rem' }}>
                        <strong>{t('account.mfa.recoveryCodesTitle')}</strong>
                        {status.has_legacy_recovery_codes && !freshCodes && (
                            <Notice tone="warning">{t('account.mfa.replaceLegacyCodes')}</Notice>
                        )}
                        <p className="muted">
                            {t('account.mfa.recoveryCodesRemaining', { count: status.recovery_codes_remaining })}
                        </p>
                        <button
                            type="button"
                            className="button button-secondary"
                            disabled={regenerateMutation.isPending}
                            onClick={() => onRegenerateCodes(() => regenerateMutation.mutate())}
                        >
                            {regenerateMutation.isPending ? t('common.saving') : t('account.mfa.regenerateCodes')}
                        </button>
                    </div>
                )}
            </div>
        </fieldset>
    )
}
