import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Notice } from '../components/Notice'
import { GridOperatorField } from '../features/zev/GridOperatorField'
import { GridOperatorSuggestion } from '../features/zev/GridOperatorSuggestion'
import { formatApiError } from '../lib/api/errors'
import { createSelfSetupZev } from '../lib/api/zev'
import { useAuth } from '../lib/auth'
import { todayBusinessIso } from '../lib/dates'
import { isValidIban, normalizeIban } from '../lib/iban'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { focusOnMount } from '../lib/useRouteFocus'
import type { SelfSetupZevInput } from '../types/api'

/** The authenticated home route can resume setup after enrolment or a new sign-in. */
export function InitialCommunityPage() {
    const { t } = useTranslation()
    const { refreshUser, logout } = useAuth()
    const navigate = useNavigate()
    const signup = useLocation().state?.signup === true
    useDocumentTitle(t('auth.verify.zevTitle'))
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
    const recipientAddressRequired = Boolean(zevForm.bank_iban?.trim())
    const [created, setCreated] = useState(false)
    const [zevLoading, setZevLoading] = useState(false)
    const [zevError, setZevError] = useState<string | null>(null)

    async function handleCreateZev(e: FormEvent) {
        e.preventDefault()
        setZevLoading(true)
        setZevError(null)
        if (recipientAddressRequired && !isValidIban(zevForm.bank_iban ?? '')) {
            e.currentTarget.querySelector<HTMLInputElement>('[name="bank_iban"]')?.focus()
            setZevError(t('auth.verify.invalidIban'))
            setZevLoading(false)
            return
        }
        if (recipientAddressRequired && (
            !zevForm.owner_address_line1?.trim()
            || !zevForm.owner_postal_code?.trim()
            || !zevForm.owner_city?.trim()
        )) {
            setZevError(t('auth.verify.ownerAddressRequiredForIban'))
            setZevLoading(false)
            return
        }
        try {
            if (!created) {
                await createSelfSetupZev({
                    ...zevForm,
                    bank_iban: normalizeIban(zevForm.bank_iban ?? ''),
                    grid_operator: zevForm.grid_operator || undefined,
                })
                setCreated(true)
            }
            await refreshUser()
            navigate('/', { replace: true })
        } catch (err) {
            setZevError(formatApiError(err))
        } finally {
            setZevLoading(false)
        }
    }

    return (
        <main className="center-screen">
            <form className="card verify-card" onSubmit={handleCreateZev}>
                {signup && <div id="verify-step" className="verify-step-badge">{t('auth.verify.step', { step: 2 })}</div>}
                <h1 ref={focusOnMount} tabIndex={-1} aria-describedby={signup ? 'verify-step' : undefined}>
                    {t('auth.verify.zevTitle')}
                </h1>
                {created ? <p role="status">{t('auth.verify.zevCreated')}</p> : <>
                    <p className="muted">{t('auth.verify.zevDescription')}</p>
                    <Link className="text-link" to="/account">{t('pages.guest.accountLink')}</Link>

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
                        <p className="muted">{t('pages.zevs.form.paymentRecipientHint')}</p>
                        <div className="payment-fields-grid aligned-fields">
                            <label className="grid-span-full">
                                <span>{t('auth.verify.zevBankName')}</span>
                                <input
                                    name="bank_name"
                                    value={zevForm.bank_name ?? ''}
                                    maxLength={200}
                                    onChange={(e) => setZevForm((f) => ({ ...f, bank_name: e.target.value }))}
                                />
                            </label>
                            <label className="grid-span-full">
                                <span>{t('auth.verify.zevIban')}</span>
                                <input
                                    name="bank_iban"
                                    value={zevForm.bank_iban ?? ''}
                                    maxLength={34}
                                    onChange={(e) => setZevForm((f) => ({ ...f, bank_iban: e.target.value }))}
                                    onBlur={(e) => setZevForm((f) => ({ ...f, bank_iban: normalizeIban(e.target.value) }))}
                                />
                                <small className="muted">{t('auth.verify.zevIbanHint')}</small>
                            </label>
                            <label>
                                <span>{t('auth.verify.addressLine1')}{recipientAddressRequired && ` ${t('common.required')}`}</span>
                                <input
                                    name="owner_address_line1"
                                    required={recipientAddressRequired}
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
                                <span>{t('auth.verify.postalCode')}{recipientAddressRequired && ` ${t('common.required')}`}</span>
                                <input
                                    name="owner_postal_code"
                                    required={recipientAddressRequired}
                                    value={zevForm.owner_postal_code ?? ''}
                                    maxLength={10}
                                    onChange={(e) => setZevForm((f) => ({ ...f, owner_postal_code: e.target.value }))}
                                />
                            </label>
                            <label>
                                <span>{t('auth.verify.city')}{recipientAddressRequired && ` ${t('common.required')}`}</span>
                                <input
                                    name="owner_city"
                                    required={recipientAddressRequired}
                                    value={zevForm.owner_city ?? ''}
                                    maxLength={100}
                                    onChange={(e) => setZevForm((f) => ({ ...f, owner_city: e.target.value }))}
                                />
                            </label>
                        </div>
                    </div>
                </>}
                {zevError ? <Notice tone="error">{zevError}</Notice> : null}

                <button className="button button-primary" type="submit" disabled={zevLoading}>
                    {zevLoading ? t('common.loading') : t(created ? 'common.retry' : 'auth.verify.zevSubmit')}
                </button>
                <button className="button button-secondary" type="button" disabled={zevLoading} onClick={logout}>
                    {t('nav.logout')}
                </button>
            </form>
        </main>
    )
}
