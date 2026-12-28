import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { beginSessionPasskey, fetchMfaStatus, inspectSessions, revokeOtherSessions, revokeSession } from '../../lib/api/auth'
import { endLocalSession } from '../../lib/api/client'
import { formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import { getPasskey, isPasskeySupported, PasskeyCancelledError } from '../../lib/webauthn'
import type { BrowserSession, SessionInspection } from '../../types/api'

export function SessionsCard() {
    const { t } = useTranslation()
    const { user, isImpersonating } = useAuth()
    const enabled = !isImpersonating && !user?.must_change_password
    const status = useQuery({ queryKey: queryKeys.auth.mfa(), queryFn: fetchMfaStatus, enabled })
    if (!enabled) return null
    const methods = status.data?.session_verification

    return (
        <div className="card">
            <h2>{t('account.sessions.title')}</h2>
            {status.isPending ? <PageSkeleton variant="lines" /> : status.isError || !methods ? (
                <Notice tone="error" onRetry={() => void status.refetch()} isRetrying={status.isFetching}>
                    {t('account.mfa.loadError')}
                </Notice>
            ) : (
                <SessionReview key={status.data.passkeys.map(key => key.id).join(',')}
                    canUsePassword={methods.password} canUsePasskey={methods.passkey && isPasskeySupported()} />
            )}
        </div>
    )
}

function SessionReview({ canUsePassword, canUsePasskey }: { canUsePassword: boolean; canUsePasskey: boolean }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { pushToast } = useToast()
    const [busy, setBusy] = useState(false)
    // The list, one-use approval and any open confirmation expire together.
    const [inspection, setInspection] = useState<(SessionInspection & { selected?: BrowserSession | 'others' }) | null>(null)
    const proof = inspection?.proof
    const selected = inspection?.selected

    useEffect(() => {
        if (!proof) return
        const timer = window.setTimeout(() => setInspection(null), 5 * 60_000)
        return () => window.clearTimeout(timer)
    }, [proof])

    async function inspect(password?: string) {
        if (busy) return
        setBusy(true)
        try {
            const input = password !== undefined ? { password } : { credential: await getPasskey(await beginSessionPasskey()) }
            setInspection(await inspectSessions(input))
        } catch (error) {
            if (!(error instanceof PasskeyCancelledError)) pushToast(formatApiError(error, t('common.error')), 'error')
        } finally {
            setBusy(false)
        }
    }

    function describe(session: BrowserSession) {
        const device = session.impersonation ? t('account.sessions.impersonation') : session.device || t('account.sessions.browser')
        return t('account.sessions.started', { device, date: formatDateTime(session.started_at, settings) })
    }

    function confirmationTitle(session: BrowserSession) {
        return session.current ? t('account.sessions.confirmCurrent') : t('account.sessions.confirmOne', { label: describe(session) })
    }

    async function revoke() {
        if (busy || !proof || !selected) return
        setBusy(true)
        setInspection(null)
        try {
            if (selected === 'others') await revokeOtherSessions(proof)
            else await revokeSession(selected.id, proof)
            if (selected !== 'others' && selected.current) endLocalSession()
            else pushToast(t(selected === 'others' ? 'account.sessions.success' : 'account.sessions.signedOut'), 'success')
        } catch (error) {
            pushToast(formatApiError(error, t('account.sessions.failed')), 'error')
        } finally {
            setBusy(false)
        }
    }

    return (
        <>
            {inspection ? <>
                <ul className="session-list">
                    {inspection.sessions.map(session => (
                        <li key={session.id}>
                            <div>
                                <strong>{session.current && t('account.sessions.current') + ' · '}{describe(session)}</strong>
                                <div className="muted">{t('account.sessions.activity', { date: formatDateTime(session.last_active_at, settings) })}</div>
                                <div className="muted">{t('account.sessions.expires', { date: formatDateTime(session.expires_at, settings) })}</div>
                            </div>
                            <button type="button" className="button button-danger button-compact" disabled={busy}
                                aria-label={confirmationTitle(session)}
                                onClick={() => setInspection({ ...inspection, selected: session })}>
                                {t('account.sessions.signOut')}
                            </button>
                        </li>
                    ))}
                </ul>
                <button type="button" className="button button-secondary" disabled={busy} onClick={() => setInspection({ ...inspection, selected: 'others' })}>
                    {t('account.sessions.signOutOthers')}
                </button>
                {selected && <ConfirmDialog
                    title={selected === 'others' ? t('account.sessions.confirmTitle') : confirmationTitle(selected)}
                    message={t(selected === 'others' ? 'account.sessions.confirmMessage' : 'account.sessions.confirmOneMessage')}
                    confirmText={t(selected === 'others' ? 'account.sessions.signOutOthers' : 'account.sessions.signOut')}
                    isDangerous
                    onCancel={() => setInspection({ ...inspection, selected: undefined })}
                    onConfirm={() => void revoke()}
                />}
            </> : <>
                <p className="muted">{t('account.sessions.description')}</p>
                {canUsePassword && (
                    <form onSubmit={event => {
                        event.preventDefault()
                        const password = String(new FormData(event.currentTarget).get('password') ?? '')
                        event.currentTarget.reset()
                        void inspect(password)
                    }}>
                        <label>
                            <span>{t('account.oldPassword')}</span>
                            <input type="password" name="password" required autoComplete="current-password" disabled={busy} />
                        </label>
                        <button className="button button-secondary" type="submit" disabled={busy}>{t('account.sessions.inspect')}</button>
                    </form>
                )}
                {canUsePasskey && <button className="button button-secondary" type="button" disabled={busy} onClick={() => void inspect()}>
                    {t('account.sessions.passkey')}
                </button>}
                {!canUsePasskey && !canUsePassword && <p>{t('account.sessions.noFactor')}</p>}
            </>}
        </>
    )
}
