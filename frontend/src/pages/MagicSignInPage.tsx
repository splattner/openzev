import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useLinkCredential } from '../components/LinkEntry'
import { useDocumentTitle } from '../lib/useDocumentTitle'

import { useLinkExchange } from '../lib/linkVisit'
import { useAuth } from '../lib/auth'
import { consumeMagicLink, type LinkChallenge } from '../lib/api/public'
import { requestFailureMessage } from '../lib/api/errors'
import { MfaChallengeForm } from '../components/MfaChallengeForm'
import { Notice } from '../components/Notice'

type Step = 'signing-in' | 'mfa-required' | 'error'

/**
 * Exchange a single-use link outside ProtectedRoute. If the account uses two-factor
 * authentication, complete the challenge before starting the participant session.
 */
export function MagicSignInPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const token = useLinkCredential()
    const exchange = useLinkExchange()
    const { completeLinkSignIn } = useAuth()
    const [step, setStep] = useState<Step>('signing-in')
    const [challenge, setChallenge] = useState<LinkChallenge | null>(null)
    const [error, setError] = useState<string | null>(null)

    // Guard the single-use token against duplicate effects in StrictMode.
    const consumed = useRef(false)

    useEffect(() => {
        if (!token || consumed.current) {
            if (!token) setStep('error')
            return
        }
        consumed.current = true

        void exchange(async current => {
            const result = await consumeMagicLink(token)
            if (!current()) return
            if (result.mfaRequired) {
                setChallenge(result)
                setStep('mfa-required')
                return
            }
            await completeLinkSignIn(current)
            if (current()) navigate('/', { replace: true })
        }).catch(err => {
            setError(requestFailureMessage(err, t) ?? null)
            setStep('error')
        })
    }, [exchange, token, completeLinkSignIn, navigate, t])

    const errorTitle = error ? 'auth.pageTitle' : 'pages.magicSignIn.errorTitle'
    useDocumentTitle(t({
        'signing-in': 'pages.magicSignIn.signingIn',
        'mfa-required': 'auth.mfa.title',
        error: errorTitle,
    }[step]))

    if (step === 'error') {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1 ref={focusOnMount} tabIndex={-1}>{t(errorTitle)}</h1>
                    {error
                        ? <Notice tone="error">{error}</Notice>
                        : <p className="muted">{t('pages.magicSignIn.errorBody')}</p>}
                    {error && <Link to="/login" replace className="button button-outline">{t('auth.oauth.backToLogin')}</Link>}
                </div>
            </main>
        )
    }

    if (step === 'mfa-required' && challenge) {
        return (
            <main className="center-screen">
                <MfaChallengeForm className="card verify-card" challenge={challenge} prompt={t('pages.magicSignIn.mfaPrompt')}>
                    <h1>{t('auth.mfa.title')}</h1>
                </MfaChallengeForm>
            </main>
        )
    }

    return (
        <main className="center-screen">
            <div className="card verify-card">
                <p className="muted" role="status">{t('pages.magicSignIn.signingIn')}</p>
            </div>
        </main>
    )
}
