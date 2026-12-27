import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../lib/auth'
import { setInitialPassword } from '../lib/api/auth'
import { formatApiError } from '../lib/api/errors'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { focusOnMount } from '../lib/useRouteFocus'
import { Notice } from '../components/Notice'

/** Shared by activation links and returning accounts, before mounting the app shell. */
export function InitialPasswordPage({ signup = false }: { signup?: boolean }) {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const { user, refreshUser, logout } = useAuth()
    const [password, setPassword] = useState('')
    const [confirmation, setConfirmation] = useState('')
    const [saving, setSaving] = useState(false)
    const [saved, setSaved] = useState(false)
    const [error, setError] = useState<string | null>(null)
    useDocumentTitle(t('auth.verify.passwordTitle'))

    async function submit(event: FormEvent) {
        event.preventDefault()
        if (saving) return
        if (!saved && password !== confirmation) {
            setError(t('auth.verify.passwordMismatch'))
            return
        }
        setSaving(true)
        setError(null)
        try {
            if (!saved) {
                await setInitialPassword(password)
                setSaved(true)
                setPassword('')
                setConfirmation('')
            }
            await refreshUser()
            navigate(signup ? '/?setup=zev' : '/', { replace: true, state: signup ? { signup } : null })
        } catch (err) {
            setError(formatApiError(err))
        } finally {
            setSaving(false)
        }
    }

    return (
        <main className="center-screen">
            <form className="card verify-card" onSubmit={submit} aria-busy={saving}>
                {signup && <div id="verify-step" className="verify-step-badge">{t('auth.verify.step', { step: 1 })}</div>}
                <h1 ref={focusOnMount} tabIndex={-1} aria-describedby={signup ? 'verify-step' : undefined}>
                    {t('auth.verify.passwordTitle')}
                </h1>
                {saved ? <p>{t('account.passwordChangedSuccess')}</p> : <>
                    <p className="muted">{t(user?.has_usable_password
                        ? 'account.passwordChangeRequiredDescription' : 'auth.verify.passwordDescription')}</p>
                    {user?.email && <input hidden readOnly autoComplete="username" name="username" value={user.email} />}
                    <label>
                        <span>{t('auth.verify.passwordLabel')}</span>
                        <input type="password" autoComplete="new-password" value={password} readOnly={saving}
                            onChange={(event) => setPassword(event.target.value)} minLength={8} required />
                    </label>
                    <label>
                        <span>{t('auth.verify.passwordConfirm')}</span>
                        <input type="password" autoComplete="new-password" value={confirmation} readOnly={saving}
                            onChange={(event) => setConfirmation(event.target.value)} minLength={8} required />
                    </label>
                </>}
                {error && <Notice tone="error">{error}</Notice>}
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
