import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../lib/auth'
import { requestEmailChange } from '../../lib/api/auth'
import { apiErrorPayload } from '../../lib/api/errors'
import { FormFieldError } from '../../components/FormFieldError'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { useFormErrors } from '../../components/useFormErrors'
import { useToast } from '../../lib/toast'

/**
 * Changing the address the account signs in with.
 *
 * Not part of the profile form: the email is the credential's anchor, so it
 * takes the current password and a confirmation link sent to the *new* address
 * before anything changes. Participant-only addresses remain manager-maintained;
 * passwordless accounts cannot re-authenticate.
 */
export function EmailChangeForm() {
    const { t } = useTranslation()
    const { user, isImpersonating } = useAuth()
    const managed = user?.can_change_email === false || user?.has_usable_password === false
    const { pushToast } = useToast()

    const [open, setOpen] = useState(false)
    const [pending, setPending] = useState(false)
    const available = !managed && !isImpersonating
    const errors = useFormErrors()
    const emailField = errors.field('new_email')
    const passwordField = errors.field('current_password')

    function close() {
        setOpen(false)
        errors.reset()
    }

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (!available || pending) return
        errors.reset()
        const data = new FormData(event.currentTarget)
        const email = String(data.get('new_email') ?? '').trim()
        setPending(true)
        try {
            await requestEmailChange(email, String(data.get('current_password') ?? ''))
            pushToast(t('account.emailChange.sent', { email }), 'success')
            close()
        } catch (err) {
            const code = apiErrorPayload(err)?.code
            if (code === 'reauth_cancelled') return
            if (code === 'bad_password') {
                errors.setFieldErrors({ current_password: t('account.emailChange.invalidPassword') })
            } else if (code === 'invalid_email' || code === 'unchanged_email') {
                errors.setFieldErrors({ new_email: t(code === 'invalid_email' ? 'account.emailChange.invalidEmail' : 'account.emailChange.unchangedEmail') })
            } else if (code === 'no_password' || code === 'managed_email') {
                errors.showError(t('account.emailChange.managed'))
            } else {
                errors.showApiError(err, t('account.emailChange.failed'))
            }
        } finally {
            setPending(false)
        }
    }

    return (
        <div style={{ display: 'grid', gap: '0.5rem' }}>
            <label>
                <span>{t('account.email')}</span>
                <input type="email" value={user?.email ?? ''} disabled style={{ cursor: 'not-allowed' }} />
            </label>

            {managed && !isImpersonating && <small className="muted">{t('account.emailChange.managed')}</small>}

            {available && (
                <div>
                    <button type="button" className="button button-secondary button-compact" onClick={() => setOpen(true)}>
                        {t('account.emailChange.button')}
                    </button>
                </div>
            )}

            <FormModal isOpen={available && open} title={t('account.emailChange.button')} onClose={close} size="xs" saving={pending}>
                <form id={errors.formId} onSubmit={submit} className="page-stack">
                    <p className="muted m-0">{t('account.emailChange.hint')}</p>
                    <fieldset className="form-grid" disabled={pending}>
                        <label className="grid-span-full">
                            <span>{t('account.emailChange.newEmail')}</span>
                            <input
                                type="email"
                                name="new_email"
                                onInput={() => errors.clearField('new_email')}
                                autoComplete="off"
                                required
                                {...emailField.controlProps}
                            />
                            <FormFieldError {...emailField} />
                        </label>
                        <label className="grid-span-full">
                            <span>{t('account.emailChange.currentPassword')}</span>
                            <input
                                type="password"
                                name="current_password"
                                onInput={() => errors.clearField('current_password')}
                                autoComplete="current-password"
                                required
                                {...passwordField.controlProps}
                            />
                            <FormFieldError {...passwordField} />
                        </label>
                    </fieldset>
                    {errors.message && <Notice tone="error">{errors.message}</Notice>}
                    <FormModalFooter
                        onCancel={close}
                        isPending={pending}
                        submitLabel={t('account.emailChange.submit')}
                    />
                </form>
            </FormModal>
        </div>
    )
}
