import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { requestFailureMessage } from '../lib/api/errors'
import type { LinkChallenge } from '../lib/api/public'
import { useLinkExchange } from '../lib/linkVisit'
import { useAuth } from '../lib/auth'
import { challengeInput } from '../lib/mfaChallenge'
import { SignInProfile } from './SignInProfile'
import { Notice } from './Notice'

/** The second factor a sign-in link or an invitation asks for before it opens the account. */
export function MfaChallengeForm({ challenge, prompt, className, children, destination }: {
    challenge: LinkChallenge
    prompt: string
    className?: string
    destination?: () => string
    /** The page's heading. */
    children: ReactNode
}) {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const { completeMfaChallenge } = useAuth()
    const [code, setCode] = useState('')
    const [error, setError] = useState<string | null>(null)
    const [loading, setLoading] = useState(false)
    const [verified, setVerified] = useState(false)

    // A passkey-only account can only answer with a recovery code.
    const recoveryOnly = challengeInput(challenge.methods, false).recovery

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        setLoading(true)
        setError(null)
        try {
            await completeMfaChallenge(challenge.mfaToken, code)
            navigate(destination?.() ?? '/', { replace: true })
        } catch (err) {
            setError(requestFailureMessage(err, t) ?? t('auth.verify.profileFailed'))
        } finally {
            setLoading(false)
        }
    }

    if (verified) {
        return (
            <div className={className}>
                {children}
                <SignInProfile failed link onLoaded={() => navigate('/', { replace: true })} />
            </div>
        )
    }

    return (
        <form className={className} onSubmit={handleSubmit}>
            {children}
            <p className="muted">{recoveryOnly ? t('auth.mfa.recoveryOnlyHint') : prompt}</p>
            <label>
                <span>{t(recoveryOnly ? 'auth.mfa.recoveryCodeLabel' : 'auth.mfa.codeLabel')}</span>
                <input
                    type="text"
                    autoComplete={recoveryOnly ? 'off' : 'one-time-code'}
                    autoFocus
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    required
                />
            </label>
            {error && <Notice tone="error">{error}</Notice>}
            <button className="button button-primary" type="submit" disabled={loading}>
                {loading ? t('common.loading') : t('auth.submit')}
            </button>
            <Link to="/login" replace className="button button-ghost">{t('auth.oauth.backToLogin')}</Link>
        </form>
    )
}
