import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useLinkCredential } from '../components/LinkEntry'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { useLinkExchange } from '../lib/linkVisit'
import { LinkProgress } from '../components/LinkProgress'
import { useAuth } from '../lib/auth'
import { verifyEmail, setInitialPassword, type VerificationPurpose } from '../lib/api/auth'
import { createSelfSetupZev } from '../lib/api/zev'
import { apiErrorPayload, formatApiError } from '../lib/api/errors'
import { todayBusinessIso } from '../lib/dates'
import { isValidIban, normalizeIban } from '../lib/iban'
import type { SelfSetupZevInput } from '../types/api'
import { GridOperatorField } from '../features/zev/GridOperatorField'
import { GridOperatorSuggestion } from '../features/zev/GridOperatorSuggestion'
import { Notice } from '../components/Notice'
import { MfaChallengeForm } from '../components/MfaChallengeForm'
import type { LinkChallenge } from '../lib/api/public'

type Step = 'verifying' | 'mfa' | 'error' | 'retry' | 'set-password'

export function VerifyEmailPage({ resume = false }: { resume?: boolean } = {}) {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const [searchParams] = useSearchParams()
    const { refreshUser, user, logout } = useAuth()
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
            if (apiErrorPayload(err)?.code === 'privileged_mfa_required' && user?.has_usable_password === false) {
                // The verification link is spent. Resume at password recovery.
                navigate('/forgot-password', { replace: true })
                return
            }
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

    if (step === 'create-zev') {
        return (
            <main className="center-screen">
                <form className="card verify-card" onSubmit={handleCreateZev}>
                    <div id="verify-step" className="verify-step-badge">{t('auth.verify.step', { step: 2 })}</div>
                    <h1 key={step} ref={focusOnMount} tabIndex={-1} aria-describedby="verify-step">{t('auth.verify.zevTitle')}</h1>
                    <p className="muted">{t('auth.verify.zevDescription')}</p>
                    {resume && (
                        <div className="actions-row">
                            <Link to="/account" className="text-link">{t('account.title')}</Link>
                            <button className="button button-secondary" type="button" onClick={logout}>{t('nav.logout')}</button>
                        </div>
                    )}

                    <label>
                        <span>{t('auth.verify.zevName')}</span>
                        <input
                            name="name"
                            value={zevForm.name}
                            onChange={(e) => setZevForm((f) => ({ ...f, name: e.target.value }))}
                            required
                        />
                    </label>

                    <label>
                        <span>{t('auth.verify.zevStartDate')}</span>
                        <input
                            name="start_date"
                            type="date"
                            value={zevForm.start_date}
                            onChange={(e) => setZevForm((f) => ({ ...f, start_date: e.target.value }))}
                            required
                        />
                    </label>

                    <label>
                        <span>{t('auth.verify.zevType')}</span>
                        <select
                            value={zevForm.zev_type}
                            onChange={(e) => setZevForm((f) => ({ ...f, zev_type: e.target.value as 'zev' | 'vzev' }))}
                        >
                            <option value="zev">{t('auth.verify.zevTypeZev')}</option>
                            <option value="vzev">{t('auth.verify.zevTypeVzev')}</option>
                        </select>
                    </label>

                    <label>
                        <span>{t('auth.verify.zevBillingInterval')}</span>
                        <select
                            value={zevForm.billing_interval}
                            onChange={(e) =>
                                setZevForm((f) => ({
                                    ...f,
                                    billing_interval: e.target.value as SelfSetupZevInput['billing_interval'],
                                }))
                            }
                        >
                            <option value="monthly">{t('auth.verify.billingMonthly')}</option>
                            <option value="quarterly">{t('auth.verify.billingQuarterly')}</option>
                            <option value="semi_annual">{t('auth.verify.billingSemiAnnual')}</option>
                            <option value="annual">{t('auth.verify.billingAnnual')}</option>
                        </select>
                    </label>

                    <label>
                        <span>{t('auth.verify.zevPostalCode')}</span>
                        <input
                            value={zevForm.postal_code ?? ''}
                            onChange={(e) => setZevForm((f) => ({ ...f, postal_code: e.target.value }))}
                        />
                        <small className="muted">{t('auth.verify.zevPostalCodeHint')}</small>
                    </label>

                    <GridOperatorField
                        label={t('auth.verify.zevGridOperator')}
                        value={zevForm.grid_operator ?? ''}
                        elcomId={zevForm.grid_operator_elcom_id ?? null}
                        onChange={(next) => setZevForm((f) => ({ ...f, ...next }))}
                    />

                    {(zevForm.postal_code ?? '').trim() && (
                        <GridOperatorSuggestion
                            postalCode={zevForm.postal_code ?? ''}
                            currentElcomId={zevForm.grid_operator_elcom_id}
                            onApplyOperator={(operator) =>
                                setZevForm((f) => ({ ...f, grid_operator: operator.name, grid_operator_elcom_id: operator.id }))
                            }
                            onApplyTariffUrl={() => {
                                // Self-setup has no ZEV ID yet, so the operator suggestion
                                // cannot offer a tariff URL.
                            }}
                        />
                    )}
                    <div className="payment-recipient-section">
                        <strong>{t('auth.verify.paymentRecipientHeader')}</strong>
                        <p className="muted">{t('auth.verify.paymentRecipientHint')}</p>
                        <div className="payment-fields-grid aligned-fields">
                            <label>
                                <span>{t('auth.verify.addressLine1')}</span>
                                <input
                                    name="owner_address_line1"
                                    value={zevForm.owner_address_line1 ?? ''}
                                    maxLength={200}
                                    onChange={(e) => setZevForm((f) => ({ ...f, owner_address_line1: e.target.value }))}
                                />
                            </label>
                            <label>
                                <span>{t('auth.verify.addressLine2')}</span>
                                <input
                                    name="owner_address_line2"
                                    value={zevForm.owner_address_line2 ?? ''}
                                    maxLength={200}
                                    onChange={(e) => setZevForm((f) => ({ ...f, owner_address_line2: e.target.value }))}
                                />
                            </label>
                            <label>
                                <span>{t('auth.verify.postalCode')}</span>
                                <input
                                    name="owner_postal_code"
                                    value={zevForm.owner_postal_code ?? ''}
                                    maxLength={10}
                                    onChange={(e) => setZevForm((f) => ({ ...f, owner_postal_code: e.target.value }))}
                                />
                            </label>
                            <label>
                                <span>{t('auth.verify.city')}</span>
                                <input
                                    name="owner_city"
                                    value={zevForm.owner_city ?? ''}
                                    maxLength={100}
                                    onChange={(e) => setZevForm((f) => ({ ...f, owner_city: e.target.value }))}
                                />
                            </label>
                            <label>
                                <span>{t('auth.verify.zevBankName')}</span>
                                <input
                                    name="bank_name"
                                    value={zevForm.bank_name ?? ''}
                                    maxLength={200}
                                    onChange={(e) => setZevForm((f) => ({ ...f, bank_name: e.target.value }))}
                                />
                            </label>
                            <label>
                                <span>{t('auth.verify.zevIban')}</span>
                                <input
                                    name="bank_iban"
                                    value={zevForm.bank_iban ?? ''}
                                    maxLength={34}
                                    onChange={(e) => setZevForm((f) => ({ ...f, bank_iban: e.target.value }))}
                                    onBlur={(e) => setZevForm((f) => ({ ...f, bank_iban: normalizeIban(e.target.value) }))}
                                />
                            </label>
                        </div>
                        <small className="muted">{t('auth.verify.zevIbanHint')}</small>
                    </div>

                    {zevError ? <Notice tone="error">{zevError}</Notice> : null}

                    <button className="button button-primary" type="submit" disabled={zevLoading}>
                        {zevLoading ? t('common.loading') : t('auth.verify.zevSubmit')}
                    </button>
                </form>
            </main>
        )
    }

    return null
}
