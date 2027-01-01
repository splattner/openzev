import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { submitMfaChallenge } from '../lib/api/auth'
import { requestFailureMessage } from '../lib/api/errors'
import type { LinkChallenge } from '../lib/api/public'
import { useLinkExchange } from '../lib/linkVisit'
import { useAuth } from '../lib/auth'
import { challengeInput } from '../lib/mfaChallenge'
import { SignInProfile } from './SignInProfile'
import { Notice } from './Notice'

/** The second factor a sign-in link or an invitation asks for before it opens the account. */
export function MfaChallengeForm({ challenge, prompt, className, children, destination, onVerified }: {
    destination?: () => string
    /** Email verification owns the profile read, including retry and recovery. */
    onVerified?: (current: () => boolean) => Promise<void>
    challenge: LinkChallenge
    prompt: string
    className?: string
    /** The page's heading. */
    children: ReactNode
}) {
    const { t } = useTranslation()
    const navigate = useNavigate()
    const { completeLinkSignIn } = useAuth()
    const exchange = useLinkExchange()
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
            await exchange(async current => {
                try {
                    await submitMfaChallenge(challenge.mfaToken, code)
                    setCode('')
                } catch (err) {
                    setError(requestFailureMessage(err, t) ?? t(recoveryOnly ? 'auth.mfa.invalidRecoveryCode' : 'auth.mfa.invalidCode'))
                    return
                }
                if (onVerified) await onVerified(current)
                else {
                    const user = await completeLinkSignIn()
                    if (!current()) return
                    if (!user) setError(t('account.sessions.ended'))
                    else navigate(destination?.() ?? '/', { replace: true })
                }
            })
        } catch {
            setVerified(true)
        } finally {
            setLoading(false)
        }
    }

    if (verified) {
        return (
            <div className={className}>
                {children}
                <SignInProfile failed link onLoaded={() => navigate(destination?.() ?? '/', { replace: true })} />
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
