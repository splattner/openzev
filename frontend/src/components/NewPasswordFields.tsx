import type { ClipboardEvent, DragEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { apiErrorPayload, formatApiError, translateApiError } from '../lib/api/errors'
import { FormFieldError } from './FormFieldError'
import { useFormErrors } from './useFormErrors'

// Keep in sync with PasswordPolicyValidator. HTML length constraints count
// UTF-16 units and maxlength can silently truncate pasted passphrases.
const MIN_LENGTH = 15
const MAX_LENGTH = 1024

export function usePasswordForm() {
    const { t } = useTranslation()
    const errors = useFormErrors()

    function read(form: HTMLFormElement) {
        errors.reset()
        // Read the actual controls, including password manager fills that
        // did not dispatch React change events.
        const data = new FormData(form)
        const password = String(data.get('newPassword') ?? '')
        const length = Array.from(password).length
        if (length < MIN_LENGTH || length > MAX_LENGTH) {
            errors.setFieldErrors({ newPassword: t('account.passwordLength') })
        } else if (password !== data.get('confirmPassword')) {
            errors.setFieldErrors({ confirmPassword: t('account.passwordsDoNotMatch') })
        } else {
            return { password, current: String(data.get('oldPassword') ?? '') }
        }
    }

    function showFailure(error: unknown) {
        const data = apiErrorPayload(error)
        const message = translateApiError(data, t)
        const fields: Record<string, string> = {}
        if (data?.old_password) fields.oldPassword = t('account.emailChange.invalidPassword')
        if (message && typeof data?.code === 'string' && (data.code.startsWith('password_') || data.code === 'initial_password_reused')) {
            fields.newPassword = message
        }
        if (Object.keys(fields).length) errors.setFieldErrors(fields)
        else errors.showError(formatApiError(error))
    }

    return { errors, read, showFailure }
}

export function NewPasswordFields({ errors, pending, autoFocus }: {
    errors: ReturnType<typeof useFormErrors>
    pending: boolean
    autoFocus?: boolean
}) {
    const { t } = useTranslation()
    const hint = `${errors.formId}-password-hint`
    const password = errors.field('newPassword', hint)
    const confirmation = errors.field('confirmPassword')

    function checkIncomingText(event: ClipboardEvent<HTMLInputElement> | DragEvent<HTMLInputElement>) {
        if (pending) {
            event.preventDefault()
            return
        }
        // Inspect the transfer before the browser silently removes line breaks.
        const data = 'clipboardData' in event ? event.clipboardData : event.dataTransfer
        if (/[\r\n]/.test(data.getData('text/plain'))) {
            event.preventDefault()
            errors.setFieldErrors({ [event.currentTarget.name]: t('account.passwordInvalid') })
        }
    }
    return <>
        <label>
            <span>{t('account.newPassword')}</span>
            <input
                type="password"
                name="newPassword"
                required
                autoFocus={autoFocus}
                readOnly={pending}
                autoComplete="new-password"
                onPaste={checkIncomingText}
                onDrop={checkIncomingText}
                onInput={() => { errors.clearField('newPassword'); errors.clearField('confirmPassword') }}
                {...password.controlProps}
            />
            <small className="muted" id={hint}>{t('account.passwordHint')}</small>
            <FormFieldError {...password} />
        </label>
        <label>
            <span>{t('account.confirmPassword')}</span>
            <input
                type="password"
                name="confirmPassword"
                required
                readOnly={pending}
                autoComplete="new-password"
                onPaste={checkIncomingText}
                onDrop={checkIncomingText}
                onInput={() => errors.clearField('confirmPassword')}
                {...confirmation.controlProps}
            />
            <FormFieldError {...confirmation} />
        </label>
    </>
}
