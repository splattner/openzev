import { useState, type FormEvent } from 'react'
import { useMutation } from '@tanstack/react-query'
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
    const [newEmail, setNewEmail] = useState('')
    const [password, setPassword] = useState('')
    const available = !managed && !isImpersonating
    const errors = useFormErrors()
    const emailField = errors.field('new_email')
    const passwordField = errors.field('current_password')

    function close() {
        setOpen(false)
        setNewEmail('')
        setPassword('')
        errors.reset()
    }

    const mutation = useMutation({
        mutationFn: ({ email, password }: { email: string; password: string }) => requestEmailChange(email, password),
        onSuccess: (_, { email }) => {
            pushToast(t('account.emailChange.sent', { email }), 'success')
            close()
        },
        onError: (err) => {
            const code = apiErrorPayload(err)?.code
            if (code === 'bad_password') {
                errors.setFieldErrors({ current_password: t('account.emailChange.invalidPassword') })
            } else if (code === 'invalid_email' || code === 'unchanged_email') {
                errors.setFieldErrors({ new_email: t(code === 'invalid_email' ? 'account.emailChange.invalidEmail' : 'account.emailChange.unchangedEmail') })
            } else if (code === 'no_password' || code === 'managed_email') {
                errors.showError(t('account.emailChange.managed'))
            } else {
                errors.showApiError(err, t('account.emailChange.failed'))
            }
        },
    })

    function submit(event: FormEvent) {
        event.preventDefault()
        if (!available || mutation.isPending) return
        errors.reset()
        mutation.mutate({ email: newEmail.trim(), password })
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

            <FormModal isOpen={available && open} title={t('account.emailChange.button')} onClose={close} size="xs" saving={mutation.isPending}>
                <form id={errors.formId} onSubmit={submit} className="page-stack">
                    <p className="muted m-0">{t('account.emailChange.hint')}</p>
                    <fieldset className="form-grid" disabled={mutation.isPending}>
                        <label className="grid-span-full">
                            <span>{t('account.emailChange.newEmail')}</span>
                            <input
                                type="email"
                                value={newEmail}
                                onChange={(event) => { setNewEmail(event.target.value); errors.clearField('new_email') }}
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
                                value={password}
                                onChange={(event) => { setPassword(event.target.value); errors.clearField('current_password') }}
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
                        isPending={mutation.isPending}
                        submitLabel={t('account.emailChange.submit')}
                    />
                </form>
            </FormModal>
        </div>
    )
}
