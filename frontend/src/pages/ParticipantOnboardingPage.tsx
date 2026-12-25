import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useDocumentTitle } from '../lib/useDocumentTitle'

import { useAuth } from '../lib/auth'
import { consumeOnboardingLink } from '../lib/api/public'
import { submitMfaChallenge } from '../lib/api/auth'
import { requestFailureMessage } from '../lib/api/errors'
import { challengeInput } from '../lib/mfaChallenge'
import { Notice } from '../components/Notice'
import { PrivacyNotice } from '../components/PrivacyNotice'

type Step = 'signing-in' | 'mfa-required' | 'welcome' | 'error'

/** A reusable invitation can sign in directly or require a second factor. */
export function ParticipantOnboardingPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const { state } = useLocation()
    const { prefix = '' } = useParams<{ prefix: string }>()
    const [searchParams] = useSearchParams()
    const secret = searchParams.get('s') ?? ''
    const { refreshUser } = useAuth()
    const [step, setStep] = useState<Step>('signing-in')
    const [zevName, setZevName] = useState('')
    const [mfaToken, setMfaToken] = useState('')
    const [mfaMethods, setMfaMethods] = useState<('totp' | 'recovery_code')[]>(['totp', 'recovery_code'])
    const [code, setCode] = useState('')
    const [error, setError] = useState<string | null>(null)
    const [mfaLoading, setMfaLoading] = useState(false)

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

        consumeOnboardingLink(prefix, secret)
            .then(async (result) => {
                if (result.mfaRequired) {
                    setMfaToken(result.mfaToken)
                    setMfaMethods(result.methods)
                    setStep('mfa-required')
                    return
                }
                setZevName(result.zev_name)
                await refreshUser()
                setStep('welcome')
                // Give people time to read the notice without leaving the reusable secret in the URL.
                navigate({ search: '' }, { replace: true, state: { onboardingComplete: true } })
            })
            .catch((err) => {
                setError(requestFailureMessage(err, t) ?? null)
                setStep('error')
            })
    }, [prefix, secret, refreshUser, navigate, state, t])

    async function handleMfaSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        setMfaLoading(true)
        setError(null)
        try {
            await submitMfaChallenge(mfaToken, code)
            await refreshUser()
            navigate('/', { replace: true })
        } catch (err) {
            setError(requestFailureMessage(err, t) ?? t(recoveryOnly ? 'auth.mfa.invalidRecoveryCode' : 'auth.mfa.invalidCode'))
        } finally {
            setMfaLoading(false)
        }
    }

    // A passkey-only account can only answer with a recovery code.
    const recoveryOnly = challengeInput(mfaMethods, false).recovery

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
                    {error && <Link to="/login" replace className="button button-outline">{t('auth.oauth.backToLogin')}</Link>}
                </>}
                {step === 'mfa-required' && <form onSubmit={handleMfaSubmit}>
                    <h1>{t('auth.mfa.title')}</h1>
                    <p className="muted">
                        {t(recoveryOnly ? 'auth.mfa.recoveryOnlyHint' : 'pages.onboarding.mfaPrompt')}
                    </p>
                    <label>
                        <span>{t(recoveryOnly ? 'auth.mfa.recoveryCodeLabel' : 'auth.mfa.codeLabel')}</span>
                        <input
                            type="text"
                            autoComplete={recoveryOnly ? 'off' : 'one-time-code'}
                            autoFocus
                            value={code}
                            onChange={(e) => setCode(e.target.value)}
                            required
                        />
                    </label>
                    {error && <Notice tone="error">{error}</Notice>}
                    <button className="button button-primary" type="submit" disabled={mfaLoading}>
                        {mfaLoading ? t('common.loading') : t('auth.submit')}
                    </button>
                    <Link to="/login" replace className="button button-ghost">{t('auth.oauth.backToLogin')}</Link>
                </form>}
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
