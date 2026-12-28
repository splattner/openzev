import { useEffect, useState, type ReactElement } from 'react'
import { matchPath, Navigate, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { InitialPasswordPage } from '../pages/InitialPasswordPage'
import { useAuth } from '../lib/auth'
import { signInDestination } from '../lib/signInDestination'
import { useCommunityAccess, type ShellRole } from '../lib/communityAccess'

export function ProtectedRoute({
    children,
    allowedRoles,
    allowUnlinked = false,
}: {
    children: ReactElement
    /** Shell roles for the selected community that may open the route (#761). */
    allowedRoles?: ShellRole[]
    /** Auth-only wrapper before the community provider resolves the selected relation. */
    allowUnlinked?: boolean
}) {
    const { t } = useTranslation()
    const { isAuthenticated, isLoading, logoutStatus, user, isImpersonating } = useAuth()
    const { shellRole } = useCommunityAccess()
    const location = useLocation()
    // Only a signed-out arrival is an email link. Never pass an outgoing
    // session's page to the next account when the user signs out.
    const [hadSession, setHadSession] = useState(isAuthenticated)
    useEffect(() => { if (isAuthenticated) setHadSession(true) }, [isAuthenticated])

    if (isLoading) {
        if (logoutStatus === 'pending') return <div className="center-screen" role="status">{t('nav.signingOut')}</div>
        return <div className="center-screen">{t('common.loading')}</div>
    }

    if (!isAuthenticated) {
        const destination = hadSession ? '/' : signInDestination(location.pathname + location.search)
        const state = destination === '/' ? undefined : { destination }
        return <Navigate to="/login" replace state={state} />
    }

    const isAccountPath = matchPath('/account', location.pathname) != null

    if (user?.must_change_password && user.privileged_mfa !== 'sign_in' && !isImpersonating) {
        if (!isAccountPath) return <Navigate to="/account" replace />
        return <InitialPasswordPage key={user.id} />
    }

    if (!allowUnlinked && shellRole === 'none' && location.pathname !== '/' && !isAccountPath) {
        return <Navigate to="/" replace />
    }

    if (allowedRoles && (!user || !allowedRoles.includes(shellRole))) {
        return <Navigate to="/" replace />
    }

    return children
}
