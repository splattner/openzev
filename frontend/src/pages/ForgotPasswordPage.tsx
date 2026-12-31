import { useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { requestPasswordReset } from '../lib/api/auth'
import { formatApiError } from '../lib/api/errors'
import { Notice } from '../components/Notice'

/** Keep the success message neutral so it never confirms whether an account exists. */
export function ForgotPasswordPage() {
    const { t } = useTranslation()
    const { state } = useLocation()
    const [email, setEmail] = useState('')
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState<string | null>(null)
    const [sent, setSent] = useState(false)

    useDocumentTitle(t('auth.forgot.title'))

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        setLoading(true)
        setError(null)
        try {
            await requestPasswordReset(email.trim())
            setSent(true)
        } catch (err) {
            setError(formatApiError(err))
        } finally {
            setLoading(false)
        }
    }

    return (
        <main className="center-screen">
            <form className="card verify-card" onSubmit={handleSubmit}>
                <h1>{t('auth.forgot.title')}</h1>
                <p role="status" className={sent ? 'success-banner' : 'muted'}>
                    {t(sent ? 'auth.forgot.success' : 'auth.forgot.description')}
                </p>
                {!sent && (
                    <>
                        <label>
                            <span>{t('auth.email')}</span>
                            <input
                                type="email"
                                autoComplete="username"
                                autoFocus
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                required
                            />
                        </label>
                        {error ? <Notice tone="error">{error}</Notice> : null}
                        <button className="button button-primary" type="submit" disabled={loading}>
                            {loading ? t('common.loading') : t('auth.forgot.submit')}
                        </button>
                    </>
                )}
                <Link to="/login" replace state={state} className="button button-outline">
                    {t('auth.forgot.back')}
                </Link>
            </form>
        </main>
    )
}
