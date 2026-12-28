import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../lib/auth'
import { changePassword, resetPassword, setInitialPassword } from '../../lib/api/auth'
import { useToast } from '../../lib/toast'
import { apiErrorPayload } from '../../lib/api/errors'
import { NewPasswordFields, usePasswordForm } from '../../components/NewPasswordFields'
import { FormFieldError } from '../../components/FormFieldError'
import { Notice } from '../../components/Notice'
import { queryKeys } from '../../lib/api/queryKeys'

/** Set, change, or explicitly recover the account password. */
export function PasswordCard({ onChanged }: { onChanged?: () => void }) {
    const { t } = useTranslation()
    const { user, refreshUser, isCurrentSession } = useAuth()
    const { pushToast } = useToast()

    const queryClient = useQueryClient()
    const form = useRef<HTMLFormElement>(null)
    const { errors, read, showFailure } = usePasswordForm()
    const oldPassword = errors.field('oldPassword')
    const [pending, setPending] = useState(false)
    const [recoveryDeadline, setRecoveryDeadline] = useState<number | null>(null)
    const [now, setNow] = useState(() => Date.now())
    const deadline = user?.password_recovery_expires_at ? Date.parse(user.password_recovery_expires_at) : 0
    const mode = user?.has_usable_password === false ? 'initial' : deadline && recoveryDeadline === deadline ? 'recovery' : 'change'
    const recoveryAvailable = deadline > now
    const submitLabel = { initial: 'account.setPassword', recovery: 'account.recoverPassword', change: 'account.changePassword' }[mode]

    useEffect(() => {
        if (!deadline) return
        const timer = setTimeout(() => setNow(Date.now()), Math.max(0, deadline - Date.now()))
        return () => clearTimeout(timer)
    }, [deadline])

    const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault()
        if (pending || !isCurrentSession()) return
        if (mode === 'recovery' && deadline <= Date.now()) {
            errors.showError(t('account.passwordRecoveryExpired'))
            return
        }
        const credentials = read(event.currentTarget)
        if (!credentials) return
        if (mode === 'change' && !credentials.current) {
            errors.setFieldErrors({ oldPassword: t('account.oldPasswordRequired') })
            return
        }

        setPending(true)
        try {
            if (mode === 'initial') await setInitialPassword(credentials.password)
            else if (mode === 'recovery') await resetPassword(credentials.password)
            else await changePassword(credentials.current, credentials.password)
            if (!isCurrentSession()) return
            onChanged?.()
            form.current?.reset()
            setRecoveryDeadline(null)
            pushToast(t('account.passwordChangedSuccess'), 'success')
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.mfa() })
            await refreshUser().catch(() => pushToast(t('account.profileRefreshFailed'), 'info'))
        } catch (error) {
            if (!isCurrentSession()) return
            const code = apiErrorPayload(error)?.code
            if (code === 'reauth_cancelled') return
            if (code === 'password_recovery_required') {
                pushToast(t('account.passwordRecoveryExpired'), 'error')
                setRecoveryDeadline(null)
                await refreshUser().catch(() => pushToast(t('account.profileRefreshFailed'), 'info'))
            } else {
                showFailure(error)
            }
        } finally {
            setPending(false)
        }
    }

    const toggleRecovery = () => {
        setRecoveryDeadline(mode === 'recovery' ? null : deadline)
        form.current?.reset()
        errors.reset()
    }
    const submitDisabled = pending || (mode === 'recovery' && !recoveryAvailable)

    return (
        <div className="card">
            <h2>{t(mode === 'initial' ? 'account.setPassword' : 'account.passwordSection')}</h2>
            {mode === 'initial' && <p className="muted">{t('account.setPasswordHelp')}</p>}
            {mode !== 'initial' && (recoveryAvailable || mode === 'recovery') && <>
                <p className="muted">{t('account.passwordRecoveryHelp')}</p>
                <button
                    type="button"
                    className="button button-secondary"
                    disabled={pending}
                    onClick={toggleRecovery}
                >
                    {t(mode === 'recovery' ? 'account.useCurrentPassword' : 'account.recoverPassword')}
                </button>
                {mode === 'recovery' && <p role="status">{t(recoveryAvailable ? 'account.passwordRecoveryActive' : 'account.passwordRecoveryExpired')}</p>}
            </>}
            <form ref={form} id={errors.formId} onSubmit={handleSubmit} aria-busy={pending}>
                {user?.email && <input hidden readOnly autoComplete="username" name="username" value={user.email} />}
                {mode === 'change' && <label>
                    <span>{t('account.oldPassword')}</span>
                    <input
                        type="password"
                        name="oldPassword"
                        readOnly={pending}
                        onInput={() => errors.clearField('oldPassword')}
                        {...oldPassword.controlProps}
                        required
                        autoComplete="current-password"
                    />
                    <FormFieldError {...oldPassword} />
                </label>}
                <NewPasswordFields errors={errors} pending={pending} />
                {errors.message && <Notice tone="error">{errors.message}</Notice>}

                <button type="submit" className="button button-primary" disabled={submitDisabled} style={{ width: '100%' }}>
                    {pending ? t('common.saving') : t(submitLabel)}
                </button>
            </form>
            <small className="muted" style={{ marginTop: '1rem', display: 'block' }}>
                {t('account.apiKeys.passwordChangeNote')}
            </small>
        </div>
    )
}
