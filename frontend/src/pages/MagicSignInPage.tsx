import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useLinkCredential } from '../components/LinkEntry'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { useLinkSignIn } from '../lib/useLinkSignIn'
import { LinkProgress } from '../components/LinkProgress'
import { consumeMagicLink } from '../lib/api/public'
import { MfaChallengeForm } from '../components/MfaChallengeForm'
import { SignInProfile } from '../components/SignInProfile'
import { Notice } from '../components/Notice'

/**
 * Exchange a single-use link outside ProtectedRoute. If the account uses two-factor
 * authentication, complete the challenge before starting the participant session.
 */
export function MagicSignInPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const token = useLinkCredential()
    const result = useLinkSignIn(
        token ? () => consumeMagicLink(token) : null,
        () => navigate('/', { replace: true }),
    )
    const { step } = result
    const error = result.step === 'error' ? result.error : undefined
    const errorTitle = error ? 'auth.pageTitle' : 'pages.magicSignIn.errorTitle'
    useDocumentTitle(t({
        'signing-in': 'pages.magicSignIn.signingIn',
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

    if (step === 'error') {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1 ref={focusOnMount} tabIndex={-1}>{t(errorTitle)}</h1>
                    {error
                        ? <Notice tone="error">{error}</Notice>
                        : <p className="muted">{t(token ? 'pages.magicSignIn.errorBody' : 'pages.magicSignIn.missingLink')}</p>}
                    {error && <Link to="/login" replace className="button button-outline">{t('auth.oauth.backToLogin')}</Link>}
                </div>
            </main>
        )
    }

    if (result.step === 'mfa-required') {
        return (
            <main className="center-screen">
                <MfaChallengeForm className="card verify-card" challenge={result.challenge} prompt={t('pages.magicSignIn.mfaPrompt')}>
                    <h1>{t('auth.mfa.title')}</h1>
                </MfaChallengeForm>
            </main>
        )
    }

    return (
        <main className="center-screen">
            <div className="card verify-card">
                <LinkProgress label={t('pages.magicSignIn.signingIn')} />
            </div>
        </main>
    )
}
