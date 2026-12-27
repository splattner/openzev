import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useLinkCredential } from '../components/LinkEntry'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { useLinkSignIn } from '../lib/useLinkSignIn'
import { LinkProgress } from '../components/LinkProgress'
import { consumeOnboardingLink } from '../lib/api/public'
import { MfaChallengeForm } from '../components/MfaChallengeForm'
import { SignInProfile } from '../components/SignInProfile'
import { Notice } from '../components/Notice'
import { PrivacyNotice } from '../components/PrivacyNotice'

/** A reusable invitation can sign in directly or require a second factor. */
export function ParticipantOnboardingPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const { state } = useLocation()
    const { prefix = '' } = useParams<{ prefix: string }>()
    const secret = useLinkCredential()
    const [zevName, setZevName] = useState<string | null>(null)
    const result = useLinkSignIn(
        prefix && secret ? () => consumeOnboardingLink(prefix, secret) : null,
        ({ zev_name }) => {
            setZevName(zev_name)
            navigate({ search: '' }, { replace: true, state: { linkVisit: state?.linkVisit, onboardingComplete: true } })
        },
    )
    const step = zevName === null ? result.step : 'welcome'
    const error = result.step === 'error' ? result.error : undefined
    const errorTitle = error ? 'auth.pageTitle' : 'pages.onboarding.errorTitle'
    useDocumentTitle(step === 'welcome'
        ? t('pages.onboarding.welcomeTitle', { zevName })
        : t({
            'signing-in': 'pages.onboarding.signingIn',
            'mfa-required': 'auth.mfa.title',
            error: errorTitle,
            retry: 'apiErrors.profileAfterSignIn',
        }[step]))

    if (result.step === 'retry') {
        return (
            <main className="center-screen">
                <div className="card verify-card"><SignInProfile failed link onLoaded={result.resume} /></div>
            </main>
        )
    }

    // Reloading the welcome screen goes through normal account access checks.
    if (state?.onboardingComplete && zevName === null) return <Navigate to="/" replace />

    return (
        <main className="center-screen">
            <div className="card verify-card">
                {step === 'signing-in' && <LinkProgress label={t('pages.onboarding.signingIn')} />}
                {step === 'error' && <>
                    <h1 ref={focusOnMount} tabIndex={-1}>{t(errorTitle)}</h1>
                    {error
                        ? <Notice tone="error">{error}</Notice>
                        : <p className="muted">{t('pages.onboarding.errorBody')}</p>}
                    <Link to="/login" replace className="button button-outline">{t('auth.oauth.backToLogin')}</Link>
                </>}
                {result.step === 'mfa-required' && (
                    <MfaChallengeForm challenge={result.challenge} prompt={t('pages.onboarding.mfaPrompt')}>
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
