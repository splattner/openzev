import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useLinkCredential } from '../components/LinkEntry'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { confirmPasswordReset } from '../lib/api/auth'
import { NewPasswordFields, usePasswordForm } from '../components/NewPasswordFields'
import { Notice } from '../components/Notice'

/** The link works across devices. Resetting the password ends all sessions and requires a fresh sign-in. */
export function ResetPasswordPage() {
    const { t } = useTranslation()
    const token = useLinkCredential()
    const { errors, read, showFailure } = usePasswordForm()
    const [loading, setLoading] = useState(false)
    const [done, setDone] = useState(false)

    useDocumentTitle(t(done ? 'auth.reset.successTitle' : 'auth.reset.title'))

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (loading) return
        const credentials = read(event.currentTarget)
        if (!credentials) return
        setLoading(true)
        try {
            await confirmPasswordReset(token, credentials.password)
            setDone(true)
        } catch (err) {
            showFailure(err)
        } finally {
            setLoading(false)
        }
    }

    if (!token) {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1>{t('auth.reset.errorTitle')}</h1>
                    <Notice tone="error">{t('auth.reset.missingToken')}</Notice>
                    <Link to="/forgot-password" className="button button-outline">
                        {t('auth.reset.requestNew')}
                    </Link>
                </div>
            </main>
        )
    }

    if (done) {
        return (
            <main className="center-screen">
                <div className="card verify-card">
                    <h1 ref={focusOnMount} tabIndex={-1}>{t('auth.reset.successTitle')}</h1>
                    <p className="muted">{t('auth.reset.successMessage')}</p>
                    <Link to="/login" className="button button-primary">
                        {t('auth.reset.toLogin')}
                    </Link>
                </div>
            </main>
        )
    }

    return (
        <main className="center-screen">
            <form id={errors.formId} className="card verify-card" onSubmit={handleSubmit} aria-busy={loading}>
                <h1>{t('auth.reset.title')}</h1>
                <p className="muted">{t('auth.reset.description')}</p>

                <NewPasswordFields errors={errors} pending={loading} autoFocus />
                {errors.message && <Notice tone="error">{errors.message}</Notice>}

                <button className="button button-primary" type="submit" disabled={loading}>
                    {loading ? t('common.loading') : t('auth.reset.submit')}
                </button>
                <Link to="/forgot-password" className="button button-ghost">
                    {t('auth.reset.requestNew')}
                </Link>
            </form>
        </main>
    )
}
