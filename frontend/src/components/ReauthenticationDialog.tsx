import { useLayoutEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import axios, { type AxiosError } from 'axios'
import { useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { beginReauthPasskey, reauthenticate, sendReauthCode } from '../lib/api/auth'
import { api } from '../lib/api/client'
import { apiErrorPayload, requestFailureMessage } from '../lib/api/errors'
import { queryKeys } from '../lib/api/queryKeys'
import { useAuth } from '../lib/auth'
import { getPasskey, isPasskeySupported, PasskeyCancelledError } from '../lib/webauthn'
import type { ReauthChallenge } from '../types/api'
import { FormModal } from './FormModal'
import { FormModalFooter } from './FormModalFooter'
import { Notice } from './Notice'

type Outcome = { proof: string; correctedPassword?: string } | 'reauth_cancelled' | 'reauth_expired'

interface Pending {
    action?: string
    challenge: ReauthChallenge
    currentPassword?: string
    finish: (outcome: Outcome) => void
}

function actionLabel(url: string, method?: string) {
    switch (url) {
        case '/auth/me/api-keys/': return 'account.tokens.newApiKey'
        case '/auth/me/change-password/': return 'account.changePassword'
        case '/auth/me/set-initial-password/': return 'account.setPassword'
        case '/auth/me/email-change/': return 'account.emailChange.button'
        case '/auth/me/mfa/recovery-codes/': return 'account.mfa.regenerateCodes'
        case '/auth/me/mfa/totp/': return method === 'delete' ? 'account.mfa.removeConfirmTitle' : 'account.mfa.setUp'
        case '/auth/me/passkeys/register/begin/': return 'account.passkeys.add'
        case '/zev/zevs/create-with-owner/':
        case '/auth/users/': return 'pages.accounts.createModal.title'
    }
    if (url.startsWith('/auth/users/')) return url.endsWith('/mfa/') ? 'pages.accounts.resetMfaTitle' : 'pages.accounts.editModal.title'
    if (url.startsWith('/auth/oauth/providers/config/')) {
        if (method === 'delete') return 'adminOAuth.deleteConfirmTitle'
        return method === 'post' ? 'adminOAuth.createTitle' : 'adminOAuth.editTitle'
    }
    if (url.startsWith('/auth/me/passkeys/')) return method === 'delete' ? 'account.passkeys.removeConfirmTitle' : 'account.passkeys.title'
    if (url.startsWith('/auth/me/social-accounts/')) return 'account.unlinkConfirmTitle'
    if (url.startsWith('/auth/oauth/link/')) return 'account.linkedAccountsSection'
}

/** Only replay the specific write that the server refused before making any change.
 * The proof stays in this request, never in shared headers or browser storage. */
function usePendingConfirmation() {
    const { key } = useLocation()
    const { user, isCurrentSession, isImpersonating } = useAuth()
    const queryClient = useQueryClient()
    const [pending, setPending] = useState<Pending | null>(null)
    useLayoutEffect(() => {
        if (!user || isImpersonating) return
        let active: Pending | undefined
        let disposed = false
        const id = api.interceptors.response.use(undefined, async (error: AxiosError<{ code: string; detail: string; params?: ReauthChallenge }>) => {
            const { response, config } = error
            const challenge = response?.data?.params
            if (response?.status !== 403 || response.data?.code !== 'reauth_required' || !challenge
                || !config?.url || !(config.url.startsWith('/auth/') || config.url === '/zev/zevs/create-with-owner/')
                || config.skipAuthReplay || active || disposed
                || !isCurrentSession() || challenge.user_id !== String(user.id)) throw error

            // Password and address changes already have a current-password field.
            const field = config.url === '/auth/me/change-password/' ? 'old_password'
                : config.url === '/auth/me/email-change/' ? 'current_password' : undefined
            const body = field ? JSON.parse(config.data) : undefined
            const action = actionLabel(config.url, config.method)
            const result = await new Promise<Outcome>(finish => {
                active = { action, challenge, currentPassword: field && body[field], finish }
                setPending(active)
            })
            active = undefined
            setPending(current => current?.challenge === challenge ? null : current)
            if (typeof result === 'string' || disposed || !isCurrentSession()) {
                response.data = { code: typeof result === 'string' ? result : 'reauth_cancelled', detail: '' }
                throw error
            }
            if (field && result.correctedPassword) body[field] = result.correctedPassword
            // Verification may already have spent a code or used a passkey,
            // even if the subsequent write is refused.
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.mfa() })
            const replay = await api.request({
                ...config, data: body ?? config.data,
                headers: config.headers.concat({ 'X-Reauth-Token': result.proof }), skipAuthReplay: true,
            })
            if (!isCurrentSession()) throw error
            return replay
        })
        return () => {
            disposed = true
            api.interceptors.response.eject(id)
            active?.finish('reauth_cancelled')
        }
    }, [user, isCurrentSession, isImpersonating, queryClient, key])

    return pending && user && pending.challenge.user_id === String(user.id) ? pending : null
}

export function ReauthenticationDialog() {
    const pending = usePendingConfirmation()
    return pending && <Confirmation key={pending.challenge.challenge} {...pending} />
}

function Confirmation({ action, challenge, currentPassword, finish }: Pending) {
    const { t } = useTranslation()
    const [busy, setBusy] = useState(false)
    const [error, setError] = useState('')
    const [sent, setSent] = useState(false)
    const [retryPassword, setRetryPassword] = useState(false)
    const { methods } = challenge
    const email = methods.includes('email')
    const password = methods.includes('password')
    const passkey = methods.includes('passkey') && isPasskeySupported()
    const cancel = () => finish('reauth_cancelled')

    async function sendCode() {
        await sendReauthCode(challenge)
        setSent(true)
    }

    async function run(action: () => Promise<void>) {
        if (busy) return
        setBusy(true)
        setError('')
        try {
            await action()
        } catch (err) {
            if (axios.isAxiosError(err) && (err.response?.status === 401 || apiErrorPayload(err)?.code === 'reauth_expired')) {
                finish('reauth_expired')
                return
            }
            if (!(err instanceof PasskeyCancelledError)) {
                setRetryPassword(true)
                setError(requestFailureMessage(err, t) ?? t('reauth.failed'))
            }
        } finally {
            setBusy(false)
        }
    }

    return (
        <FormModal isOpen size="xs" title={t('reauth.title')} onClose={cancel} dirty={false} saving={busy}>
            <form className="page-stack" onSubmit={event => {
                event.preventDefault()
                const form = new FormData(event.currentTarget)
                void run(async () => {
                    if (email && !sent) return sendCode()
                    const code = form.get('code')?.toString()
                    const entered = form.get('password')?.toString()
                    const proof = await reauthenticate(challenge, email
                        ? { method: 'email', email_code: String(form.get('emailCode')), code }
                        : { method: 'password', password: entered ?? currentPassword ?? '', code })
                    finish({ proof, correctedPassword: entered })
                })
            }}>
                <p>{action && <strong>{t(action)}<br /></strong>}<span className="muted">{t('reauth.help')}</span></p>
                {passkey && <button type="button" className="button button-secondary" disabled={busy}
                    onClick={event => {
                        const form = event.currentTarget.form
                        const corrected = form && currentPassword !== undefined && retryPassword
                            ? new FormData(form).get('password')?.toString() : undefined
                        void run(async () => {
                            const credential = await getPasskey(await beginReauthPasskey(challenge))
                            finish({ proof: await reauthenticate(challenge, { method: 'passkey', credential }), correctedPassword: corrected })
                        })
                    }}>{t('reauth.passkey')}</button>}
                {password && (currentPassword === undefined || retryPassword) && <label>
                    <span>{t('auth.password')}</span>
                    <input disabled={busy} name="password" type="password" autoComplete="current-password" required />
                </label>}
                {email && (sent ? <label>
                    <span>{t('reauth.emailCode')}</span>
                    <input disabled={busy} name="emailCode" autoComplete="one-time-code" required />
                </label> : <p>{t('reauth.emailHelp')}</p>)}
                {sent && <button type="button" className="button button-secondary" disabled={busy}
                    onClick={event => {
                        const form = event.currentTarget.form
                        void run(async () => {
                            await sendCode()
                            form?.reset()
                        })
                    }}>{t('reauth.resend')}</button>}
                {(password || sent) && methods.includes('recovery_code') && <label>
                    <span>{t(methods.includes('totp') ? 'reauth.factor' : 'auth.mfa.recoveryCodeLabel')}</span>
                    <input disabled={busy} name="code" autoComplete="one-time-code" required />
                </label>}
                {!password && !email && !passkey && <Notice tone="error">{t('reauth.unsupported')}</Notice>}
                {error && <Notice tone="error">{error}</Notice>}
                {(password || email) ? <FormModalFooter onCancel={cancel} isPending={busy}
                    submitLabel={t(email && !sent ? 'reauth.send' : 'common.confirm')} pendingLabel={t('common.loading')} />
                    : <button type="button" className="button button-secondary" disabled={busy} onClick={cancel}>{t('common.cancel')}</button>}
            </form>
        </FormModal>
    )
}
