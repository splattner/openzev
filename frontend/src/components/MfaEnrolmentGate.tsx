import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../lib/auth'
import { fetchMfaStatus } from '../lib/api/auth'
import { queryKeys } from '../lib/api/queryKeys'
import { formatDateTime, useAppSettings } from '../lib/appSettings'
import { mfaGateState } from '../lib/mfaGate'
import { PrivilegedMfaSetup } from './PrivilegedMfaSetup'

/**
 * Require two-factor enrolment before entering the app (two-factor authentication spec §7.3).
 * During the grace period users can dismiss the prompt for the session. Keep /account open for
 * enrolment and exempt impersonating admins, who cannot enrol for someone else.
 */
export function MfaEnrolmentGate({ children, waitForStatus = false }: { children: ReactNode; waitForStatus?: boolean }) {
    const { t } = useTranslation()
    const { isAuthenticated, isImpersonating, logout, user } = useAuth()
    const location = useLocation()
    const [dismissed, setDismissed] = useState(false)
    // Read once: the gate re-evaluates on the next navigation or reload, and a
    // render-time Date.now() would make the output unstable between renders.
    const [now] = useState(() => Date.now())

    const statusQuery = useQuery({
        queryKey: queryKeys.auth.mfa(),
        queryFn: fetchMfaStatus,
        enabled: isAuthenticated && !isImpersonating && !user?.privileged_mfa,
    })

    if (user?.privileged_mfa) return <PrivilegedMfaSetup key={user.id} user={user} />

    const status = statusQuery.data
    // An enrolment prompt would unmount the signup form and lose the user's input.
    if (waitForStatus && !status) {
        return (
            <main className="center-screen">
                {statusQuery.isError ? (
                    <div className="card verify-card">
                        <p role="alert">{t('auth.verify.mfaStatusFailed')}</p>
                        <button className="button button-primary" onClick={() => void statusQuery.refetch()}>
                            {t('common.retry')}
                        </button>
                        <Link className="text-link" to="/account">{t('pages.guest.accountLink')}</Link>
                    </div>
                ) : <p role="status">{t('common.loading')}</p>}
            </main>
        )
    }
    const state = mfaGateState(status, { now, dismissed, impersonating: isImpersonating, pathname: location.pathname })
    if (state === 'pass' || !status) return <>{children}</>
    const inGrace = state === 'grace'

    return (
        <MfaInterstitial
            graceUntil={inGrace ? status.grace_until : null}
            onLater={() => setDismissed(true)}
            onLogout={logout}
        />
    )
}

function MfaInterstitial({
    graceUntil,
    onLater,
    onLogout,
}: {
    graceUntil: string | null
    onLater: () => void
    onLogout: () => void
}) {
    const { t } = useTranslation()
    // Only here, not in the gate: the gate wraps the whole app shell and must
    // not need settings context for the common case of not gating anyone.
    const { settings } = useAppSettings()

    return (
        <div className="center-screen">
            <div className="card public-invoice-card" role="alertdialog" aria-labelledby="mfa-gate-title">
                <h2 id="mfa-gate-title">{t('mfaGate.title')}</h2>
                <p>{t('mfaGate.body')}</p>
                {graceUntil ? (
                    <p className="muted">{t('mfaGate.graceUntil', { date: formatDateTime(graceUntil, settings) })}</p>
                ) : (
                    <p className="muted">{t('mfaGate.graceOver')}</p>
                )}
                <div className="actions-row">
                    <Link className="button button-primary" to="/account?tab=security">
                        {t('mfaGate.setUp')}
                    </Link>
                    {graceUntil ? (
                        <button type="button" className="button button-secondary" onClick={onLater}>
                            {t('mfaGate.later')}
                        </button>
                    ) : (
                        <button type="button" className="button button-secondary" onClick={onLogout}>
                            {t('nav.logout')}
                        </button>
                    )}
                </div>
            </div>
        </div>
    )
}
