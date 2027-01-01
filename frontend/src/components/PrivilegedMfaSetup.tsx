import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { PasskeysBlock } from '../features/account/PasskeysBlock'
import { PasswordCard } from '../features/account/PasswordCard'
import { RecoveryCodesNotice } from '../features/account/RecoveryCodesNotice'
import { TotpBlock } from '../features/account/TotpBlock'
import { useAuth } from '../lib/auth'
import { focusOnMount } from '../lib/useRouteFocus'
import type { User } from '../types/api'
import { Notice } from './Notice'
import { PageHeader } from './PageHeader'

/** No application shell, account management or community requests during bootstrap. */
export function PrivilegedMfaSetup({ user }: { user: User }) {
    const { t } = useTranslation()
    const { logout, sessionExpiring } = useAuth()
    const [codes, setCodes] = useState<string[]>()
    const signIn = user.privileged_mfa === 'sign_in' || codes !== undefined
    const recover = signIn && user.must_change_password && user.has_usable_password === false
    const title = recover ? t('auth.verify.passwordTitle') : signIn ? t('auth.mfa.title') : user.must_change_password
        ? t('auth.verify.passwordTitle') : t('mfaGate.title')

    return (
        <main className="center-screen">
            <div className="card verify-card">
                <div key={title} ref={focusHeading}><PageHeader title={title} /></div>
                {sessionExpiring && <Notice tone="warning" role="alert">{t('account.sessions.expiring')}</Notice>}
                {codes?.length ? <RecoveryCodesNotice codes={codes} onDismiss={() => setCodes([])} /> : null}
                {recover ? (
                    <>
                        <p>{t('mfaGate.setupExpired')}</p>
                        <Link to="/forgot-password" replace className="button button-primary">{t('auth.forgot.link')}</Link>
                    </>
                ) : signIn ? (
                    <>
                        <p>{t('mfaGate.signInAgain')}</p>
                        <Link to="/login" replace className="button button-primary">{t('auth.signIn')}</Link>
                    </>
                ) : user.must_change_password ? (
                    <PasswordCard />
                ) : (
                    <>
                        <p>{t('mfaGate.privileged')}</p>
                        <PasskeysBlock passkeys={[]} onRecoveryCodes={setCodes} />
                        <TotpBlock device={null} onRecoveryCodes={setCodes} />
                    </>
                )}
                <button type="button" className="button button-secondary" onClick={logout}>
                    {t('mfaGate.signOutEverywhere')}
                </button>
            </div>
        </main>
    )
}

function focusHeading(container: HTMLDivElement | null) {
    if (container) focusOnMount(container.querySelector('h1'))
}
