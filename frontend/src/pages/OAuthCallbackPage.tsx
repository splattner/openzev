import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { focusOnMount } from '../lib/useRouteFocus'
import { useAuth } from '../lib/auth'
import { oauthTokenExchange } from '../lib/api/auth'
import { requestFailureMessage } from '../lib/api/errors'
import { Notice } from '../components/Notice'

/**
 * Handles the redirect back from the OAuth provider callback.
 *
 * The backend redirects the browser to:
 *   /oauth/callback?code=<exchange_code>
 *
 * This page exchanges the short-lived code for JWT tokens via the API and
 * then stores them in the auth context exactly like a normal login.
 */
export function OAuthCallbackPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const [searchParams] = useSearchParams()
    const { refreshUser } = useAuth()
    const [error, setError] = useState<{ message: string; temporary?: boolean }>()
    const didRun = useRef(false)

    useEffect(() => {
        if (didRun.current) return
        didRun.current = true

        const oauthError = searchParams.get('oauth_error')
        if (oauthError) {
            const key = `auth.oauth.errors.${oauthError}`
            const translated = t(key)
            setError({ message: translated === key ? t('auth.oauth.errors.generic', { code: oauthError }) : translated })
            return
        }

        const code = searchParams.get('code')
        if (!code) {
            setError({ message: t('auth.oauth.errors.missingCode') })
            return
        }

        oauthTokenExchange(code)
            .then(() => {
                return refreshUser()
            })
            .then(() => {
                navigate('/', { replace: true })
            })
            .catch((err) => {
                const failure = requestFailureMessage(err, t)
                setError(failure ? { message: failure, temporary: true } : { message: t('auth.oauth.errors.exchangeFailed') })
            })
    }, [navigate, refreshUser, searchParams, t])

    const errorTitle = error?.temporary ? 'auth.pageTitle' : 'auth.oauth.errors.title'
    useDocumentTitle(t(error ? errorTitle : 'auth.oauth.completing'))

    if (error) {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1 ref={focusOnMount} tabIndex={-1}>{t(errorTitle)}</h1>
                    <Notice tone="error">{error.message}</Notice>
                    <Link to="/login" replace className="button button-primary">
                        {t('auth.oauth.backToLogin')}
                    </Link>
                </div>
            </main>
        )
    }

    return (
        <main className="center-screen">
            <div className="card verify-card">
                <p className="muted" role="status">{t('auth.oauth.completing')}</p>
            </div>
        </main>
    )
}
