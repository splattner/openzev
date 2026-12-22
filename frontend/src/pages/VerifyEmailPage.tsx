import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { useAuth } from '../lib/auth'
import { verifyEmail, setInitialPassword, type VerificationPurpose } from '../lib/api/auth'
import { createSelfSetupZev } from '../lib/api/zev'
import { formatApiError } from '../lib/api/errors'
import { todayBusinessIso } from '../lib/dates'
import { isValidIban, normalizeIban } from '../lib/iban'
import type { SelfSetupZevInput } from '../types/api'
import { GridOperatorField } from '../features/zev/GridOperatorField'
import { GridOperatorSuggestion } from '../features/zev/GridOperatorSuggestion'
import { Notice } from '../components/Notice'

type Step = 'verifying' | 'error' | 'set-password' | 'create-zev' | 'done'

export function VerifyEmailPage() {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const [searchParams] = useSearchParams()
    const { refreshUser, user } = useAuth()
    const started = useRef(false)

    const [step, setStep] = useState<Step>('verifying')
    const [purpose, setPurpose] = useState<VerificationPurpose>('signup')
    const [errorMsg, setErrorMsg] = useState<string | null>(null)

    // Set-password step state
    const [password, setPassword] = useState('')
    const [confirmPassword, setConfirmPassword] = useState('')
    const [pwLoading, setPwLoading] = useState(false)
    const [pwError, setPwError] = useState<string | null>(null)

    // Create-ZEV step state
    const [zevForm, setZevForm] = useState<SelfSetupZevInput>({
        name: '',
        start_date: todayBusinessIso(),
        zev_type: 'zev',
        billing_interval: 'annual',
        grid_operator: '',
        bank_iban: '',
        bank_name: '',
        owner_address_line1: '',
        owner_address_line2: '',
        owner_postal_code: '',
        owner_city: '',
    })
    const [zevLoading, setZevLoading] = useState(false)
    const [zevError, setZevError] = useState<string | null>(null)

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
            .then((verifiedPurpose) => {
                setPurpose(verifiedPurpose)
                return refreshUser()
            })
            .then(() => {
                setStep('set-password')
            })
            .catch((err) => {
                setErrorMsg(formatApiError(err))
                setStep('error')
            })
    }, [searchParams, refreshUser, t])

    // Step 1: set password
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
            await refreshUser()
            // Someone invited to an existing ZEV has nothing to set up (#761).
            if (purpose === 'invitation') {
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

    // Step 2: create ZEV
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
    useDocumentTitle(step === 'done' ? undefined : t({
        verifying: 'auth.verify.verifying',
        error: 'auth.verify.errorTitle',
        'set-password': 'auth.verify.passwordTitle',
        'create-zev': 'auth.verify.zevTitle',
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

    if (step === 'error') {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1>{t('auth.verify.errorTitle')}</h1>
                    <Notice tone="error">{errorMsg}</Notice>
                    <Link to="/login" className="button button-outline">
                        {t('auth.submit')}
                    </Link>
                </div>
            </main>
        )
    }

    if (step === 'set-password') {
        return (
            <main className="center-screen">
                <form className="card verify-card" onSubmit={handleSetPassword}>
                    {purpose === 'signup' && (
                        <div id="verify-step" className="verify-step-badge">{t('auth.verify.step', { step: 1 })}</div>
                    )}
                    <h1 key={step} ref={focusOnMount} tabIndex={-1} aria-describedby={purpose === 'signup' ? 'verify-step' : undefined}>
                        {t('auth.verify.passwordTitle')}
                    </h1>
                    <p className="muted">{t('auth.verify.passwordDescription')}</p>

                    {user?.email && <input hidden readOnly autoComplete="username" name="username" value={user.email} />}
                    <label>
                        <span>{t('auth.verify.passwordLabel')}</span>
                        <input
                            type="password"
                            autoComplete="new-password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            minLength={8}
                            required
                        />
                    </label>

                    <label>
                        <span>{t('auth.verify.passwordConfirm')}</span>
                        <input
                            type="password"
                            autoComplete="new-password"
                            value={confirmPassword}
                            onChange={(e) => setConfirmPassword(e.target.value)}
                            minLength={8}
                            required
                        />
                    </label>

                    {pwError ? <Notice tone="error">{pwError}</Notice> : null}

                    <button className="button button-primary" type="submit" disabled={pwLoading}>
                        {pwLoading ? t('common.loading') : t('auth.verify.passwordSubmit')}
                    </button>
                </form>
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
                                // No zev id exists yet during self-setup, so
                                // GridOperatorSuggestion never offers the URL
                                // step here — nothing to wire up.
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
