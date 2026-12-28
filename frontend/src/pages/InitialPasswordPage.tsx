import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import type { useLinkExchange } from '../lib/linkVisit'
import { useAuth } from '../lib/auth'
import { setInitialPassword } from '../lib/api/auth'
import { NewPasswordFields, usePasswordForm } from '../components/NewPasswordFields'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { focusOnMount } from '../lib/useRouteFocus'
import { Notice } from '../components/Notice'

/** Shared by activation links and returning accounts, before mounting the app shell. */
export function InitialPasswordPage({ signup = false, exchange }: { signup?: boolean; exchange?: ReturnType<typeof useLinkExchange> }) {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const { user, refreshUser, logout } = useAuth()
    const { errors, read, showFailure } = usePasswordForm()
    const [saving, setSaving] = useState(false)
    const [saved, setSaved] = useState(false)
    useDocumentTitle(t('auth.verify.passwordTitle'))

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (saving) return
        const form = event.currentTarget
        const credentials = saved ? undefined : read(form)
        if (!saved && !credentials) return
        setSaving(true)
        errors.reset()
        try {
            const save = async (isCurrent: () => boolean) => {
                if (credentials) {
                    await setInitialPassword(credentials.password)
                    setSaved(true)
                    form.reset()
                }
                if (!isCurrent()) return
                await refreshUser({ isCurrent })
                if (!isCurrent()) return
                navigate(signup ? '/?setup=zev' : '/', { replace: true, state: signup ? { signup } : null })
            }
            if (exchange) await exchange(save)
            else await save(() => true)
        } catch (err) {
            showFailure(err)
        } finally {
            setSaving(false)
        }
    }

    return (
        <main className="center-screen">
            <form id={errors.formId} className="card verify-card" onSubmit={submit} aria-busy={saving}>
                {signup && <div id="verify-step" className="verify-step-badge">{t('auth.verify.step', { step: 1 })}</div>}
                <h1 ref={focusOnMount} tabIndex={-1} aria-describedby={signup ? 'verify-step' : undefined}>
                    {t('auth.verify.passwordTitle')}
                </h1>
                {saved ? <p>{t('account.passwordChangedSuccess')}</p> : <>
                    <p className="muted">{t(user?.has_usable_password
                        ? 'account.passwordChangeRequiredDescription' : 'auth.verify.passwordDescription')}</p>
                    {user?.email && <input hidden readOnly autoComplete="username" name="username" value={user.email} />}
                    <NewPasswordFields errors={errors} pending={saving} />
                </>}
                {errors.message && <Notice tone="error">{errors.message}</Notice>}
                <button className="button button-primary" type="submit" disabled={saving}>
                    {saving ? t('common.saving') : t(saved ? 'common.retry' : 'auth.verify.passwordSubmit')}
                </button>
                <div className="actions-row actions-row-wrap">
                    <Link to="/forgot-password" className="button button-ghost">{t('auth.forgot.link')}</Link>
                    <button className="button button-secondary" type="button" onClick={() => {
                        logout()
                        navigate('/login', { replace: true })
                    }} disabled={saving}>
                        {t('nav.logout')}
                    </button>
                </div>
            </form>
        </main>
    )
}
