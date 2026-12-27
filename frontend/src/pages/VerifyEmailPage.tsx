import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { useAuth } from '../lib/auth'
import { InitialPasswordPage } from './InitialPasswordPage'
import { MfaChallengeForm } from '../components/MfaChallengeForm'
import type { LinkChallenge } from '../lib/api/public'
import { verifyEmail, type VerificationPurpose } from '../lib/api/auth'
import { formatApiError } from '../lib/api/errors'
import type { User } from '../types/api'
import { Notice } from '../components/Notice'

type Step = 'verifying' | 'mfa' | 'error' | 'retry' | 'set-password'

export function VerifyEmailPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const [searchParams] = useSearchParams()
    const { refreshUser } = useAuth()
    const started = useRef(false)

    const [step, setStep] = useState<Step>('verifying')
    const [purpose, setPurpose] = useState<VerificationPurpose>('signup')
    const [errorMsg, setErrorMsg] = useState<string | null>(null)

    const [challenge, setChallenge] = useState<LinkChallenge | null>(null)

    const continueSignIn = useCallback((user: User) => {
        if (user.must_change_password) setStep('set-password')
        else navigate('/', { replace: true })
    }, [navigate])

    const loadProfile = useCallback(async () => {
        try {
            continueSignIn(await refreshUser({ newSession: true }))
        } catch (err) {
            setErrorMsg(formatApiError(err))
            setStep('retry')
        }
    }, [continueSignIn, refreshUser])

    useEffect(() => {
        // The token is single-use, even when Strict Mode replays this effect.
        if (started.current) return
        started.current = true
        const token = searchParams.get('token')?.trim()
        if (!token) {
            setErrorMsg(t('auth.verify.missingToken'))
            setStep('error')
            return
        }

        verifyEmail(token)
            .then(async ({ purpose, challenge }) => {
                setPurpose(purpose)
                if (challenge) {
                    setChallenge(challenge)
                    setStep('mfa')
                    return
                }
                await loadProfile()
            })
            .catch((err) => {
                setErrorMsg(formatApiError(err))
                setStep('error')
            })
    }, [searchParams, loadProfile, t])

    useDocumentTitle(t({
        verifying: 'auth.verify.verifying',
        mfa: 'auth.mfa.title',
        error: 'auth.verify.errorTitle',
        retry: 'auth.verify.profileFailed',
        'set-password': 'auth.verify.passwordTitle',
    }[step]))

    if (step === 'verifying') {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <p className="muted" role="status">{t('auth.verify.verifying')}</p>
                </div>
            </main>
        )
    }

    if (step === 'error' || step === 'retry') {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1>{t(step === 'retry' ? 'auth.verify.profileFailed' : 'auth.verify.errorTitle')}</h1>
                    <Notice tone="error">{errorMsg}</Notice>
                    {step === 'retry' && <button className="button button-primary" onClick={() => {
                        setStep('verifying')
                        void loadProfile()
                    }}>{t('common.retry')}</button>}
                    <Link to="/login" className="button button-outline">
                        {t('auth.submit')}
                    </Link>
                </div>
            </main>
        )
    }

    if (step === 'mfa' && challenge) {
        return (
            <main className="center-screen">
                <MfaChallengeForm className="card verify-card" challenge={challenge}
                    prompt={t('pages.magicSignIn.mfaPrompt')} onAuthenticated={continueSignIn}>
                    <h1 ref={focusOnMount} tabIndex={-1}>{t('auth.mfa.title')}</h1>
                </MfaChallengeForm>
            </main>
        )
    }

    if (step === 'set-password') {
        return <InitialPasswordPage signup={purpose === 'signup'} />
    }

    return null
}
