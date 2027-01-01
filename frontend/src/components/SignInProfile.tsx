import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { captureSignIn } from '../lib/api/client'
import { useLinkExchange } from '../lib/linkVisit'
import { useAuth } from '../lib/auth'
import type { User } from '../types/api'
import { Notice } from './Notice'

/** The session exists. Retry only the profile, never the credential or link. */
export function SignInProfile({ onLoaded, onBackToLogin, failed = false, link = false, verifiedEmail = false }: {
    onLoaded: (user: User) => void
    onBackToLogin?: () => void
    failed?: boolean
    link?: boolean
    verifiedEmail?: boolean
}) {
    const { t } = useTranslation()
    const { refreshUser, completeLinkSignIn } = useAuth()
    const exchange = useLinkExchange()
    const started = useRef(failed)
    const [belongsToSignIn] = useState(captureSignIn)
    const [changed, setChanged] = useState(false)
    const [error, setError] = useState(failed)
    const [loading, setLoading] = useState(false)
    const load = useCallback(async () => {
        if (!belongsToSignIn()) return setChanged(true)
        setLoading(true)
        let user: User | undefined
        try {
            if (link) {
                await exchange(async current => {
                    if (!belongsToSignIn()) return setChanged(true)
                    const profile = await completeLinkSignIn()
                    if (current()) user = profile
                })
            } else {
                user = (await refreshUser('signed-in')) ?? undefined
                if (!user) setChanged(true)
            }
        } catch {
            if (belongsToSignIn()) setError(true)
            else setChanged(true)
            return
        } finally {
            setLoading(false)
        }
        if (!belongsToSignIn()) return setChanged(true)
        if (user) onLoaded(user)
    }, [belongsToSignIn, completeLinkSignIn, exchange, link, onLoaded, refreshUser])

    useEffect(() => {
        if (started.current) return
        started.current = true
        void load()
    }, [load])

    if (!changed && !error) return <p role="status">{t('common.loading')}</p>
    return (
        <>
            {changed
                ? <Notice tone="error">{t('auth.oauth.errors.invalid_state')}</Notice>
                : <Notice tone="error" onRetry={load} isRetrying={loading}>{t('apiErrors.profileAfterSignIn')}</Notice>}
            {verifiedEmail && !changed && <Notice tone="warning">{t('auth.verify.recoverPassword')}</Notice>}
            {verifiedEmail ? (
                !changed && <Link to="/forgot-password" replace className="button button-outline">{t('auth.forgot.title')}</Link>
            ) : onBackToLogin ? (
                <button type="button" className="button button-ghost" disabled={loading} onClick={onBackToLogin}>
                    {t('auth.oauth.backToLogin')}
                </button>
            ) : changed ? (
                <Link to="/login" replace className="text-link">{t('auth.oauth.backToLogin')}</Link>
            ) : (
                <Link to="/forgot-password" className="text-link">{t('auth.forgot.link')}</Link>
            )}
        </>
    )
}
