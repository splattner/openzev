import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useLinkCredential } from '../components/LinkEntry'
import { useDocumentTitle } from '../lib/useDocumentTitle'

import { useLinkExchange } from '../lib/linkVisit'
import { useAuth } from '../lib/auth'
import { consumeOnboardingLink, type LinkChallenge } from '../lib/api/public'
import { requestFailureMessage } from '../lib/api/errors'
import { MfaChallengeForm } from '../components/MfaChallengeForm'
import { Notice } from '../components/Notice'
import { PrivacyNotice } from '../components/PrivacyNotice'

type Step = 'signing-in' | 'mfa-required' | 'welcome' | 'error'

/** A reusable invitation can sign in directly or require a second factor. */
export function ParticipantOnboardingPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const { state } = useLocation()
    const { prefix = '' } = useParams<{ prefix: string }>()
    const secret = useLinkCredential()
    const exchange = useLinkExchange()
    const { completeLinkSignIn } = useAuth()
    const [step, setStep] = useState<Step>('signing-in')
    const [zevName, setZevName] = useState('')
    const [challenge, setChallenge] = useState<LinkChallenge | null>(null)
    const [error, setError] = useState<string | null>(null)

    // StrictMode replays the effect, but each visit should consume the link only once.
    const consumed = useRef(false)

    useEffect(() => {
        if (consumed.current) return
        // Reloading the welcome screen goes through the normal account access checks.
        if (!secret && state?.onboardingComplete) {
            navigate('/', { replace: true })
            return
        }
        if (!prefix || !secret) {
            setStep('error')
            return
        }
        consumed.current = true

        void exchange(async current => {
            const result = await consumeOnboardingLink(prefix, secret)
            if (!current()) return
            if (result.mfaRequired) {
                setChallenge(result)
                setStep('mfa-required')
                return
            }
            await completeLinkSignIn(current)
            if (!current()) return
            setZevName(result.zev_name)
            setStep('welcome')
            // A refreshed welcome page opens the account through the normal session checks.
            navigate({ search: '' }, { replace: true, state: { linkVisit: state?.linkVisit, onboardingComplete: true } })
        }).catch(err => {
            setError(requestFailureMessage(err, t) ?? null)
            setStep('error')
        })
    }, [exchange, prefix, secret, completeLinkSignIn, navigate, state, t])

    const errorTitle = error ? 'auth.pageTitle' : 'pages.onboarding.errorTitle'
    useDocumentTitle(step === 'welcome'
        ? t('pages.onboarding.welcomeTitle', { zevName })
        : t({
            'signing-in': 'pages.onboarding.signingIn',
            'mfa-required': 'auth.mfa.title',
            error: errorTitle,
        }[step]))

    return (
        <main className="center-screen">
            <div className="card verify-card">
                {step === 'signing-in' && <p className="muted" role="status">{t('pages.onboarding.signingIn')}</p>}
                {step === 'error' && <>
                    <h1 ref={focusOnMount} tabIndex={-1}>{t(errorTitle)}</h1>
                    {error
                        ? <Notice tone="error">{error}</Notice>
                        : <p className="muted">{t('pages.onboarding.errorBody')}</p>}
                    <Link to="/login" replace className="button button-outline">{t('auth.oauth.backToLogin')}</Link>
                </>}
                {step === 'mfa-required' && challenge && (
                    <MfaChallengeForm challenge={challenge} prompt={t('pages.onboarding.mfaPrompt')}>
                        <h1>{t('auth.mfa.title')}</h1>
                    </MfaChallengeForm>
                )}
                {step === 'welcome' && <>
                    <h1 ref={focusOnMount} tabIndex={-1}>{t('pages.onboarding.welcomeTitle', { zevName })}</h1>
                    <p className="muted">{t('pages.onboarding.welcomeBody')}</p>
                    <Link className="button button-primary" to="/" replace>
                        {t('pages.onboarding.openAccount')}
                    </Link>
                </>}
                <PrivacyNotice />
            </div>
        </main>
    )
}
