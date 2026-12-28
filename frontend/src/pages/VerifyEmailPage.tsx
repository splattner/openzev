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
import { MfaChallengeForm } from '../components/MfaChallengeForm'
import type { LinkChallenge } from '../lib/api/public'

type Step = 'verifying' | 'mfa' | 'error' | 'retry' | 'set-password'

export function VerifyEmailPage({ resume = false }: { resume?: boolean } = {}) {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const token = useLinkCredential().trim()
    const { completeLinkSignIn, isLoading, user } = useAuth()
    const exchange = useLinkExchange()
    const started = useRef(false)

    const [step, setStep] = useState<Step>(resume ? 'create-zev' : 'verifying')
    const [challenge, setChallenge] = useState<LinkChallenge>()
    const [purpose, setPurpose] = useState<VerificationPurpose>('signup')
    const [errorMsg, setErrorMsg] = useState<string | null>(null)

    const [challenge, setChallenge] = useState<LinkChallenge | null>(null)

    const continueSignIn = useCallback((user: User) => {
        if (user.must_change_password) setStep('set-password')
        else navigate('/', { replace: true })
    }, [navigate])

    const loadProfile = useCallback(async (current: () => boolean) => {
        try {
            const profile = await completeLinkSignIn()
            if (current() && profile) continueSignIn(profile)
        } catch {
            if (current()) setStep('retry')
        }
    }, [continueSignIn, completeLinkSignIn])

    useEffect(() => {
        // The token is single-use, even when Strict Mode replays this effect.
        if (resume || started.current) return
        started.current = true
        if (!token) {
            setErrorMsg(t('auth.verify.missingToken'))
            setStep('error')
            return
        }

        verifyEmail(token)
            .then(async verifiedPurpose => {
                if (typeof verifiedPurpose !== 'string') {
                    setChallenge(verifiedPurpose)
                    return
                }
                setPurpose(verifiedPurpose)
                await refreshUser()
                setStep('set-password')
            })
            .catch((err) => {
                setErrorMsg(formatApiError(err))
                setStep('error')
            })
    }, [searchParams, refreshUser, resume, t])

    async function handleSetPassword(e: FormEvent) {
        e.preventDefault()
        if (password !== confirmPassword) {
            setPwError(t('auth.verify.passwordMismatch'))
            return
        }
        setPwLoading(true)
        setPwError(null)
        try {
            await setInitialPassword(password)
            const me = await refreshUser()
            // Someone invited to an existing ZEV has nothing to set up (#761).
            if (purpose === 'invitation' || me.privileged_mfa) {
                navigate('/', { replace: true })
                return
            }
            setStep('create-zev')
        } catch (err) {
            setPwError(formatApiError(err))
        } finally {
            setPwLoading(false)
        }
    }

    async function handleCreateZev(e: FormEvent) {
        e.preventDefault()
        setZevLoading(true)
        setZevError(null)
        if (zevForm.bank_iban?.trim() && !isValidIban(zevForm.bank_iban)) {
            setZevError(t('auth.verify.invalidIban'))
            setZevLoading(false)
            return
        }
        if (zevForm.bank_iban?.trim() && (
            !zevForm.owner_address_line1?.trim()
            || !zevForm.owner_postal_code?.trim()
            || !zevForm.owner_city?.trim()
        )) {
            setZevError(t('auth.verify.ownerAddressRequiredForIban'))
            setZevLoading(false)
            return
        }
        try {
            await createSelfSetupZev({
                ...zevForm,
                bank_iban: normalizeIban(zevForm.bank_iban ?? ''),
                grid_operator: zevForm.grid_operator || undefined,
            })
            // Refresh user in context so ProtectedRoute sees isAuthenticated
            // before the route change is committed.
            await refreshUser()
            navigate('/', { replace: true })
        } catch (err) {
            setZevError(formatApiError(err))
        } finally {
            setZevLoading(false)
        }
    }

    // `done` hands over to the app, which titles itself.
    useDocumentTitle(challenge ? t('auth.mfa.title') : step === 'done' ? undefined : t({
        verifying: 'auth.verify.verifying',
        mfa: 'auth.mfa.title',
        error: errorTitle,
        retry: 'auth.verify.profileFailed',
        'set-password': 'auth.verify.passwordTitle',
    }[step]))

    if (challenge) {
        return (
            <main className="center-screen">
                <MfaChallengeForm className="card verify-card" challenge={challenge} prompt={t('pages.magicSignIn.mfaPrompt')}>
                    <h1 ref={focusOnMount} tabIndex={-1}>{t('auth.mfa.title')}</h1>
                </MfaChallengeForm>
            </main>
        )
    }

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

    if (step === 'error') {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1 ref={focusOnMount} tabIndex={-1}>{t(errorTitle)}</h1>
                    <Notice tone="error">{errorMsg}</Notice>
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
