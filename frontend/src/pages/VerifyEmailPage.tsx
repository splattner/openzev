import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useLinkCredential } from '../components/LinkEntry'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { useLinkExchange } from '../lib/linkVisit'
import { LinkProgress } from '../components/LinkProgress'
import { useAuth } from '../lib/auth'
import { InitialPasswordPage } from './InitialPasswordPage'
import { MfaChallengeForm } from '../components/MfaChallengeForm'
import type { LinkChallenge } from '../lib/api/public'
import { verifyEmail, type VerificationPurpose } from '../lib/api/auth'
import { SignInProfile } from '../components/SignInProfile'
import { formatApiError, requestFailureMessage } from '../lib/api/errors'
import type { User } from '../types/api'
import { Notice } from '../components/Notice'

type Step = 'verifying' | 'mfa' | 'error' | 'retry' | 'set-password'

export function VerifyEmailPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const token = useLinkCredential().trim()
    const { completeLinkSignIn, isLoading, user, sessionChanged } = useAuth()
    const exchange = useLinkExchange()
    const [verifiedSession, setVerifiedSession] = useState<string>()
    const started = useRef(false)

    const [step, setStep] = useState<Step>('verifying')
    const [purpose, setPurpose] = useState<VerificationPurpose>('signup')
    const [errorMsg, setErrorMsg] = useState<string | null>(null)

    const [challenge, setChallenge] = useState<LinkChallenge | null>(null)

    const continueSignIn = useCallback((user: User) => {
        if (user.must_change_password && user.privileged_mfa !== 'sign_in') {
            setVerifiedSession(user.session_context)
            setStep('set-password')
        }
        else navigate('/', { replace: true })
    }, [navigate])

    const loadProfile = useCallback(async (current: () => boolean) => {
        try {
            const profile = await completeLinkSignIn()
            if (!current()) return
            if (profile) continueSignIn(profile)
            else {
                setErrorMsg(t('account.sessions.ended'))
                setStep('error')
            }
        } catch {
            if (current()) setStep('retry')
        }
    }, [continueSignIn, completeLinkSignIn, t])

    useEffect(() => {
        // The token is single-use, even when Strict Mode replays this effect.
        if (started.current || isLoading) return
        started.current = true
        if (!token) {
            setErrorMsg(t('auth.verify.missingToken'))
            setStep('error')
            return
        }

        void exchange(async current => {
            const result = await verifyEmail(token)
            if (current()) setPurpose(result.purpose)
            if (result.mfaRequired) {
                if (!current()) return
                setChallenge(result)
                setStep('mfa')
                return
            }
            await loadProfile(current)
        }).catch(err => {
            setErrorMsg(requestFailureMessage(err, t) ?? formatApiError(err))
            setStep('error')
        })
    }, [token, exchange, isLoading, loadProfile, t])

    const resumePassword = !token && (user?.must_change_password || user?.has_usable_password === false)
    const errorTitle = resumePassword ? 'auth.verify.passwordTitle' : 'auth.verify.errorTitle'
    useDocumentTitle(t({
        verifying: 'auth.verify.verifying',
        mfa: 'auth.mfa.title',
        error: errorTitle,
        retry: 'auth.verify.profileFailed',
        'set-password': 'auth.verify.passwordTitle',
    }[step]))

    if (step === 'verifying') {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <LinkProgress label={t('auth.verify.verifying')} />
                </div>
            </main>
        )
    }

    if (resumePassword) {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1>{t(errorTitle)}</h1>
                    <p className="muted">{t('auth.verify.passwordDescription')}</p>
                    <Link to="/account" className="button button-primary">{t('pages.onboarding.openAccount')}</Link>
                    <Link className="text-link" to="/forgot-password">{t('auth.forgot.link')}</Link>
                </div>
            </main>
        )
    }

    if (step === 'retry') {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1 ref={focusOnMount} tabIndex={-1}>{t('auth.verify.profileFailed')}</h1>
                    <SignInProfile failed link verifiedEmail onLoaded={continueSignIn} />
                    <Link to="/login" replace className="button button-ghost">{t('auth.submit')}</Link>
                </div>
            </main>
        )
    }

    const changed = step === 'set-password' && (!verifiedSession || verifiedSession !== user?.session_context)
    if (step === 'error' || changed) {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1 ref={focusOnMount} tabIndex={-1}>{t(errorTitle)}</h1>
                    <Notice tone="error">{changed ? t(sessionChanged ? 'account.sessions.changed' : 'account.sessions.ended') : errorMsg}</Notice>
                    <Link to="/login" replace className="button button-outline">
                        {t('auth.submit')}
                    </Link>
                    <Link className="text-link" to="/forgot-password">{t('auth.forgot.link')}</Link>
                </div>
            </main>
        )
    }

    if (step === 'mfa' && challenge) {
        return (
            <main className="center-screen">
                <MfaChallengeForm className="card verify-card" challenge={challenge}
                    prompt={t('pages.magicSignIn.mfaPrompt')} onVerified={loadProfile}>
                    <h1 ref={focusOnMount} tabIndex={-1}>{t('auth.mfa.title')}</h1>
                </MfaChallengeForm>
            </main>
        )
    }

    if (step === 'set-password') {
        return <InitialPasswordPage key={user?.id} exchange={exchange} signup={purpose === 'signup'} />
    }

    return null
}
