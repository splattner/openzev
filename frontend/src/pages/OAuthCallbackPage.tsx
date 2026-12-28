import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { focusOnMount } from '../lib/useRouteFocus'
import { SignInProfile } from '../components/SignInProfile'
import { consumeOAuthAlert } from '../lib/meteringAlertLogin'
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
    const [exchanged, setExchanged] = useState(false)
    const [error, setError] = useState<{ message: string; temporary?: boolean }>()
    const didRun = useRef(false)
    const [challenge, setChallenge] = useState<LinkChallenge>()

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
            .then(async result => {
                if (result.mfaRequired) {
                    setChallenge(result)
                    return
                }
                await refreshUser()
                navigate(consumeOAuthAlert(), { replace: true })
            })
            .catch((err) => {
                const failure = requestFailureMessage(err, t)
                setError(failure ? { message: failure, temporary: true } : { message: t('auth.oauth.errors.exchangeFailed') })
            })
    }, [searchParams, t])

    const errorTitle = error?.temporary ? 'auth.pageTitle' : 'auth.oauth.errors.title'
    useDocumentTitle(t(challenge ? 'auth.mfa.title' : error ? errorTitle : 'auth.oauth.completing'))

    if (challenge) {
        return (
            <main className="center-screen">
                <MfaChallengeForm className="card verify-card" challenge={challenge}
                    prompt={t('pages.magicSignIn.mfaPrompt')} destination={consumeOAuthAlert}>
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
                {exchanged
                    ? <SignInProfile
                        onLoaded={() => navigate(consumeOAuthAlert(), { replace: true })}
                        onBackToLogin={() => navigate('/login', { replace: true })}
                    />
                    : <p className="muted" role="status">{t('auth.oauth.completing')}</p>}
            </div>
        </main>
    )
}
