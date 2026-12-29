import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { focusOnMount } from '../lib/useRouteFocus'
import { SignInProfile } from '../components/SignInProfile'
import { useAuth } from '../lib/auth'
import { consumeOAuthDestination } from '../lib/signInDestination'
import { oauthTokenExchange } from '../lib/api/auth'
import { requestFailureMessage } from '../lib/api/errors'
import { Notice } from '../components/Notice'
import { MfaChallengeForm } from '../components/MfaChallengeForm'
import type { LinkChallenge } from '../lib/api/public'

/** Exchange the single-use code for session cookies, then reload the signed-in user. */
export function OAuthCallbackPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const [searchParams] = useSearchParams()
    const { isLoading } = useAuth()
    const [exchangedDestination, setExchangedDestination] = useState<string>()
    const [error, setError] = useState<{ message: string; temporary?: boolean; destination: string }>()
    const didRun = useRef(false)
    const [challenge, setChallenge] = useState<LinkChallenge>()
    const [challengeDestination, setChallengeDestination] = useState('/')

    useEffect(() => {
        // Let the initial identity check (including any cookie refresh) settle
        // before exchanging the one-use code for a different session.
        if (didRun.current) return
        if (isLoading && searchParams.get('code') && !searchParams.has('oauth_error')) {
            // Leave time to sign in again before the single-use code expires.
            const timer = window.setTimeout(() => {
                didRun.current = true
                setError({ destination: consumeOAuthDestination(), message: t('auth.oauth.errors.exchangeFailed') })
            }, 15_000)
            return () => window.clearTimeout(timer)
        }
        didRun.current = true
        const destination = consumeOAuthDestination()

        const oauthError = searchParams.get('oauth_error')
        if (oauthError) {
            const key = `auth.oauth.errors.${oauthError}`
            const translated = t(key)
            setError({ destination, message: translated === key ? t('auth.oauth.errors.generic', { code: oauthError }) : translated })
            return
        }

        const code = searchParams.get('code')
        if (!code) {
            setError({ destination, message: t('auth.oauth.errors.missingCode') })
            return
        }

        oauthTokenExchange(code)
            .then(result => {
                if (result.mfaRequired) {
                    setChallengeDestination(destination)
                    setChallenge(result)
                } else setExchangedDestination(destination)
            })
            .catch((err) => {
                const failure = requestFailureMessage(err, t)
                setError({ destination, message: failure ?? t('auth.oauth.errors.exchangeFailed'), temporary: !!failure })
            })
    }, [isLoading, searchParams, t])

    const errorTitle = error?.temporary ? 'auth.pageTitle' : 'auth.oauth.errors.title'
    useDocumentTitle(t(challenge ? 'auth.mfa.title' : error ? errorTitle : 'auth.oauth.completing'))

    if (challenge) {
        return (
            <main className="center-screen">
                <MfaChallengeForm className="card verify-card" challenge={challenge}
                    prompt={t('pages.magicSignIn.mfaPrompt')} destination={() => challengeDestination}>
                    <h1 ref={focusOnMount} tabIndex={-1}>{t('auth.mfa.title')}</h1>
                </MfaChallengeForm>
            </main>
        )
    }

    if (error) {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1 ref={focusOnMount} tabIndex={-1}>{t(errorTitle)}</h1>
                    <Notice tone="error">{error.message}</Notice>
                    <Link to="/login" state={{ destination: error.destination }} replace className="button button-primary">
                        {t('auth.oauth.backToLogin')}
                    </Link>
                </div>
            </main>
        )
    }

    return (
        <main className="center-screen">
            <div className="card verify-card">
                {exchangedDestination
                    ? <SignInProfile
                        onLoaded={user => navigate(user.must_change_password ? '/account' : exchangedDestination, { replace: true })}
                        onBackToLogin={() => navigate('/login', { replace: true, state: { destination: exchangedDestination } })}
                    />
                    : <p className="muted" role="status">{t('auth.oauth.completing')}</p>}
            </div>
        </main>
    )
}
