import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faFingerprint } from '@fortawesome/free-solid-svg-icons'
import { AppFooter } from '../components/AppFooter'
import { SolarVillage } from '../components/SolarVillage'
import { FormModal } from '../components/FormModal'
import { FormModalFooter } from '../components/FormModalFooter'
import { Notice, QueryErrorNotice } from '../components/Notice'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { SignInProfileError, useAuth } from '../lib/auth'
import { SignInProfile } from '../components/SignInProfile'
import { useToast } from '../lib/toast'
import { fetchRegistrationEnabled, fetchOAuthProviders, oauthLoginInitiate, register as apiRegister } from '../lib/api/auth'
import { formatApiError, requestFailureMessage } from '../lib/api/errors'
import { queryKeys } from '../lib/api/queryKeys'
import { consumeOAuthDestination, rememberOAuthDestination, signInDestination } from '../lib/signInDestination'
import { challengeInput } from '../lib/mfaChallenge'
import { isPasskeySupported, PasskeyCancelledError } from '../lib/webauthn'

export function LoginPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const destination = signInDestination(useLocation().state?.destination)
    const { user, login, completeMfaChallenge, loginWithPasskey, logoutStatus, checkLogout, logout, logoutFailed, sessionChanged, sessionEnded } = useAuth()
    const { pushToast } = useToast()
    const featureFlagsQuery = useQuery({
        queryKey: queryKeys.auth.registrationEnabled(),
        queryFn: fetchRegistrationEnabled,
        staleTime: 60_000,
    })
    const oauthProvidersQuery = useQuery({
        queryKey: queryKeys.auth.oauthProviders(),
        queryFn: fetchOAuthProviders,
        staleTime: 60_000,
    })

    // Login state
    const [email, setEmail] = useState('')
    const [password, setPassword] = useState('')
    const [profileFailed, setProfileFailed] = useState(false)
    const [error, setError] = useState<string | null>(null)
    const [loading, setLoading] = useState(false)
    const [oauthLoading, setOauthLoading] = useState<string | null>(null)
    const [passkeyLoading, setPasskeyLoading] = useState(false)
    const busy = loading || oauthLoading !== null || passkeyLoading || logoutStatus === 'checking'
    // Feature-detected, never sniffed: hide the button where the browser has no
    // WebAuthn rather than offering something that cannot work.
    const passkeySupported = isPasskeySupported()

    useEffect(() => {
        // Back from the provider can restore the pre-redirect loading state.
        function resumeLogin(event: PageTransitionEvent) {
            if (event.persisted) setOauthLoading(null)
        }
        window.addEventListener('pageshow', resumeLogin)
        return () => window.removeEventListener('pageshow', resumeLogin)
    }, [])

    // Second step of a two-factor login (spec 2026-09-two-factor-authentication.md
    // §5.1). Set once the password step reports mfa_required; the form below
    // swaps to a code entry in place of the password fields.
    const [pendingMfa, setPendingMfa] = useState<{ mfaToken: string; methods: ('totp' | 'recovery_code')[] } | null>(null)
    const [mfaCode, setMfaCode] = useState('')
    const [preferRecovery, setPreferRecovery] = useState(false)
    // A passkey-only account has no authenticator app, so the form can only
    // take a recovery code (challengeInput decides, from what the server offered).
    const mfaInput = challengeInput(pendingMfa?.methods ?? ['totp', 'recovery_code'], preferRecovery)
    const useRecoveryCode = mfaInput.recovery

    const [showModal, setShowModal] = useState(false)
    const modalOpen = useRef(false)
    const [regEmail, setRegEmail] = useState('')
    const registering = useRef(false)
    const registration = useMutation({
        mutationFn: apiRegister,
        // Surface a connection error immediately so reconnecting does not submit a signup later.
        networkMode: 'always',
        // Closing the dialog does not stop the request, so a failure must still reach the user.
        onError: (err) => { if (!modalOpen.current) pushToast(formatApiError(err), 'error') },
        onSettled: () => { registering.current = false },
    })
    const registrationOpener = useRef<HTMLButtonElement>(null)
    const registrationStatus = useRef<HTMLDivElement>(null)
    const registrationSucceeded = registration.isSuccess
    useLayoutEffect(() => {
        // Replacing the form can remove the focused control while the dialog stays open.
        if (registrationSucceeded && document.activeElement === document.body) {
            registrationStatus.current?.closest<HTMLElement>('[role="dialog"]')?.focus()
        }
    }, [registrationSucceeded])
    // Fail closed: if the registration-enabled request is missing, errored, or
    // blocked, do not advertise self-registration. The backend still enforces
    // the flag, so this only affects UI/operational correctness.
    const selfRegistrationEnabled = featureFlagsQuery.data === true

    const oauthProviders = oauthProvidersQuery.data ?? []

    // A failed OAuth login redirects back here with ?oauth_error=<slug>. Until
    // this ran, every one of those slugs was dropped silently and the user was
    // returned to the login form with no explanation at all.
    const [searchParams, setSearchParams] = useSearchParams()
    const handledOauthError = useRef(false)
    useEffect(() => {
        if (handledOauthError.current) return
        const oauthError = searchParams.get('oauth_error')
        if (!oauthError) return
        handledOauthError.current = true
        const key = `auth.oauth.errors.${oauthError}`
        const translated = t(key)
        setError(translated === key ? t('auth.oauth.errors.generic', { code: oauthError }) : translated)
        const next = new URLSearchParams(searchParams)
        next.delete('oauth_error')
        setSearchParams(next, { replace: true, state: { destination: consumeOAuthDestination(destination) } })
    }, [destination, searchParams, setSearchParams, t])

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (busy) return
        setLoading(true)
        setError(null)
        const form = event.currentTarget
        const formData = new FormData(form)
        const submittedEmail = String(formData.get('email') ?? '').trim()
        const submittedPassword = String(formData.get('password') ?? '')
        setEmail(submittedEmail)
        setPassword(submittedPassword)
        try {
            const outcome = await login(submittedEmail, submittedPassword)
            if (outcome.status === 'mfa_required') {
                setPendingMfa({ mfaToken: outcome.mfaToken, methods: outcome.methods })
                return
            }
            navigate(outcome.user.must_change_password ? '/account' : destination, { replace: true })
        } catch (err) {
            if (err instanceof SignInProfileError) setProfileFailed(true)
            else setError(requestFailureMessage(err, t) ?? t('auth.invalid'))
        } finally {
            setLoading(false)
        }
    }

    async function handleMfaSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (!pendingMfa) return
        setLoading(true)
        setError(null)
        try {
            const user = await completeMfaChallenge(pendingMfa.mfaToken, mfaCode)
            navigate(user.must_change_password ? '/account' : destination, { replace: true })
        } catch (err) {
            if (err instanceof SignInProfileError) setProfileFailed(true)
            else setError(requestFailureMessage(err, t) ?? t(useRecoveryCode ? 'auth.mfa.invalidRecoveryCode' : 'auth.mfa.invalidCode'))
        } finally {
            setLoading(false)
        }
    }

    function cancelMfaChallenge() {
        setPendingMfa(null)
        setMfaCode('')
        setPreferRecovery(false)
        setError(null)
    }

    // A user-verified passkey signs in on its own — no password (ADR 0020). The
    // email field, when filled in, only narrows which credentials the browser
    // offers; it is not required and not validated here.
    async function handlePasskeyLogin() {
        setPasskeyLoading(true)
        setError(null)
        try {
            const user = await loginWithPasskey(email.trim() || undefined)
            navigate(user.must_change_password ? '/account' : destination, { replace: true })
        } catch (err) {
            // Dismissing the browser prompt is a choice, not an error.
            if (err instanceof SignInProfileError) setProfileFailed(true)
            else if (!(err instanceof PasskeyCancelledError)) setError(requestFailureMessage(err, t) ?? t('auth.passkey.failed'))
        } finally {
            setPasskeyLoading(false)
        }
    }

    async function handleOAuthLogin(providerSlug: string) {
        setOauthLoading(providerSlug)
        setError(null)
        try {
            const { redirect_url } = await oauthLoginInitiate(providerSlug)
            rememberOAuthDestination(destination)
            window.location.replace(redirect_url)
        } catch (err) {
            setError(requestFailureMessage(err, t) ?? t('auth.oauth.errors.initFailed'))
            setOauthLoading(null)
        }
    }

    function handleRegister(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        const address = regEmail.trim()
        if (!address || registering.current || registration.isPending) return
        registering.current = true
        registration.mutate({ email: address })
    }

    function openModal() {
        modalOpen.current = true
        setShowModal(true)
    }

    function closeModal() {
        modalOpen.current = false
        setShowModal(false)
        if (!registering.current && !registration.isPending) {
            setRegEmail('')
            registration.reset()
        }
    }

    useDocumentTitle(t(pendingMfa ? 'auth.mfa.title' : 'auth.pageTitle'))

    return (
        <div className="login-shell">
            <main className="login-split">
                <div className="login-brand">
                    <img src="/brand/openzev-mark-light.svg" alt="" />
                    <img src="/brand/openzev-wordmark-light.svg" alt={t('app.title')} />
                </div>
                {profileFailed ? (
                    <div className="login-card">
                        <h1>{t('auth.pageTitle')}</h1>
                        <SignInProfile
                            failed
                            onLoaded={user => navigate(user.must_change_password ? '/account' : destination, { replace: true })}
                            onBackToLogin={() => {
                                cancelMfaChallenge()
                                setPassword('')
                                setProfileFailed(false)
                            }}
                        />
                    </div>
                ) : pendingMfa ? (
                    <form key="mfa" className="login-card" onSubmit={handleMfaSubmit}>
                        <header>
                            <h1>{t('auth.mfa.title')}</h1>
                            <p className="muted">
                                {t(mfaInput.canToggle ? (useRecoveryCode ? 'auth.mfa.enterRecoveryCode' : 'auth.mfa.enterCode') : 'auth.mfa.recoveryOnlyHint')}
                            </p>
                        </header>

                        <label>
                            <span>{useRecoveryCode ? t('auth.mfa.recoveryCodeLabel') : t('auth.mfa.codeLabel')}</span>
                            {useRecoveryCode ? (
                                <input
                                    type="text"
                                    autoComplete="off"
                                    autoFocus
                                    value={mfaCode}
                                    onChange={(e) => setMfaCode(e.target.value)}
                                    required
                                />
                            ) : (
                                <input
                                    type="text"
                                    inputMode="numeric"
                                    autoComplete="one-time-code"
                                    autoFocus
                                    maxLength={6}
                                    value={mfaCode}
                                    onChange={(e) => setMfaCode(e.target.value)}
                                    required
                                />
                            )}
                        </label>

                        {error ? <Notice tone="error">{error}</Notice> : null}

                        <button className="button button-primary" type="submit" disabled={busy}>
                            {loading ? t('common.loading') : t('auth.submit')}
                        </button>

                        {mfaInput.canToggle && (
                            <button
                                type="button"
                                className="button button-ghost"
                                onClick={() => {
                                    setPreferRecovery((previous) => !previous)
                                    setMfaCode('')
                                    setError(null)
                                }}
                            >
                                {t(useRecoveryCode ? 'auth.mfa.useCodeInstead' : 'auth.mfa.useRecoveryCodeInstead')}
                            </button>
                        )}

                        {passkeySupported && (
                            <button
                                type="button"
                                className="button button-ghost"
                                disabled={passkeyLoading}
                                onClick={() => void handlePasskeyLogin()}
                            >
                                {t('auth.mfa.usePasskeyInstead')}
                            </button>
                        )}

                        <button type="button" className="button button-ghost" onClick={cancelMfaChallenge}>
                            {t('auth.mfa.back')}
                        </button>
                    </form>
                ) : (
                    <form className="login-card" onSubmit={handleSubmit}>
                        <header>
                            <h1>{t('auth.welcome')}</h1>
                            <p className="muted">{t('auth.signIn')}</p>
                            {user && <Link to={destination} className="button button-secondary">
                                {t('account.sessions.continueAs', { account: user.email || user.username })}
                            </Link>}
                            {sessionEnded && <Notice tone="warning">{t(sessionChanged ? 'account.sessions.changed' : 'account.sessions.ended')}</Notice>}
                        </header>
                        {logoutStatus === 'pending' && <p role="status">{t('nav.signingOut')}</p>}
                        {logoutStatus === 'confirmed' && <p role="status">{t('nav.signedOut')}</p>}
                        {(logoutStatus === 'failed' || logoutStatus === 'checking') && (
                            <Notice tone="error" actions={<>
                                <button type="button" className="button button-secondary button-compact"
                                    disabled={busy} onClick={async () => {
                                        if (await checkLogout()) navigate('/', { replace: true })
                                    }}>
                                    {t(logoutStatus === 'checking' ? 'common.loading' : 'nav.checkLogout')}
                                </button>
                                {logoutFailed && <button type="button" className="button button-secondary button-compact"
                                    disabled={busy} onClick={logout}>{t('common.retry')}</button>}
                            </>}>
                                {t('apiErrors.logoutUnconfirmed')}
                            </Notice>
                        )}

                        <label>
                            <span>{t('auth.email')}</span>
                            <input
                                type="email"
                                name="email"
                                autoComplete="username"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                required
                            />
                        </label>

                        <div className="login-password">
                            <label htmlFor="login-password">{t('auth.password')}</label>
                            <input
                                id="login-password"
                                type="password"
                                name="password"
                                autoComplete="current-password"
                                value={password}
                                onChange={(e) => setPassword(e.target.value)}
                                required
                            />
                            <Link to="/forgot-password" replace={destination !== '/'} state={{ destination }} className="text-link">{t('auth.forgot.link')}</Link>
                        </div>

                        {error ? <Notice tone="error">{error}</Notice> : null}

                        <button className="button button-primary" type="submit" disabled={busy}>
                            {loading ? t('common.loading') : t('auth.submit')}
                        </button>

                        {oauthProvidersQuery.isError && (
                            <QueryErrorNotice query={oauthProvidersQuery} messageKey="account.providersLoadError" />
                        )}

                        {(passkeySupported || oauthProviders.length > 0) && (
                            <>
                                <div className="login-divider">
                                    <span>{t('auth.oauth.or')}</span>
                                </div>
                                <div className="oauth-provider-list">
                                    {passkeySupported && (
                                        <button
                                            type="button"
                                            className="button button-outline oauth-provider-button"
                                            disabled={busy}
                                            onClick={() => void handlePasskeyLogin()}
                                        >
                                            <FontAwesomeIcon icon={faFingerprint} aria-hidden="true" />
                                            {passkeyLoading ? t('common.loading') : t('auth.passkey.signIn')}
                                        </button>
                                    )}
                                    {oauthProviders.map((provider) => (
                                        <button
                                            key={provider.name}
                                            type="button"
                                            className="button button-outline oauth-provider-button"
                                            disabled={busy}
                                            onClick={() => void handleOAuthLogin(provider.name)}
                                        >
                                            {oauthLoading === provider.name
                                                ? t('common.loading')
                                                : t('auth.oauth.loginWith', { provider: provider.display_name })}
                                        </button>
                                    ))}
                                </div>
                            </>
                        )}
                    </form>
                )}

                <div className="login-register-panel">
                    {selfRegistrationEnabled && (
                        <section className="login-register-inner" aria-labelledby="registration-title">
                            <h2 id="registration-title">{t('auth.register.title')}</h2>
                            <p>{t('auth.register.description')}</p>
                            <button ref={registrationOpener} className="button button-outline" type="button" onClick={openModal}>
                                {t('auth.register.cta')}
                            </button>
                        </section>
                    )}
                    <SolarVillage />
                </div>
            </main>

            <FormModal
                isOpen={showModal}
                title={t('auth.register.modalTitle')}
                size="xs"
                onClose={closeModal}
                dirty={!registration.isPending && !registrationSucceeded && regEmail.trim() !== ''}
                returnFocusRef={registrationOpener}
            >
                <div ref={registrationStatus} role="status">
                    {registrationSucceeded && <div className="success-banner">{t('auth.register.success')}</div>}
                    {registration.isPending && <p className="muted mb-1">{t('common.actionContinues')}</p>}
                </div>
                {registrationSucceeded ? (
                    <div className="dialog-actions mt-1">
                        <button type="button" className="button button-primary" onClick={closeModal}>{t('common.close')}</button>
                    </div>
                ) : (
                    <form onSubmit={handleRegister} aria-busy={registration.isPending}>
                        <label>
                            <span>{t('auth.register.email')}</span>
                            <input
                                type="email"
                                value={regEmail}
                                onChange={(e) => setRegEmail(e.target.value)}
                                placeholder={t('auth.register.emailPlaceholder')}
                                readOnly={registration.isPending}
                                required
                            />
                        </label>

                        {registration.isError && <Notice tone="error">{formatApiError(registration.error)}</Notice>}

                        <FormModalFooter
                            onCancel={closeModal}
                            isPending={registration.isPending}
                            cancelLabel={registration.isPending ? t('common.close') : undefined}
                            submitLabel={t(registration.isPending ? 'common.loading' : 'auth.register.submitModal')}
                        />
                    </form>
                )}
            </FormModal>

            <AppFooter />
        </div>
    )
}
