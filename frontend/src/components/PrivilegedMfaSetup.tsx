import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PasskeysBlock } from '../features/account/PasskeysBlock'
import { PasswordCard } from '../features/account/PasswordCard'
import { RecoveryCodesNotice } from '../features/account/RecoveryCodesNotice'
import { TotpBlock } from '../features/account/TotpBlock'
import { useAuth } from '../lib/auth'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { focusOnMount } from '../lib/useRouteFocus'
import type { User } from '../types/api'

/** No application shell, account management or community requests during bootstrap. */
export function PrivilegedMfaSetup({ user }: { user: User }) {
    const { t } = useTranslation()
    const { logout } = useAuth()
    const [codes, setCodes] = useState<string[]>()
    const signIn = user.privileged_mfa === 'sign_in' || Boolean(codes)
    const title = signIn ? t('auth.mfa.title') : user.must_change_password
        ? t('auth.verify.passwordTitle') : t('mfaGate.title')
    useDocumentTitle(title)

    return (
        <main className="center-screen">
            <div className="card verify-card">
                <h1 ref={focusOnMount} tabIndex={-1}>{title}</h1>
                {codes?.length ? <RecoveryCodesNotice codes={codes} onDismiss={() => setCodes([])} /> : null}
                {signIn ? <p>{t('mfaGate.signInAgain')}</p> : user.must_change_password ? (
                    <PasswordCard />
                ) : (
                    <>
                        <p>{t('mfaGate.privileged')}</p>
                        <PasskeysBlock passkeys={[]} onRecoveryCodes={setCodes} />
                        <TotpBlock device={null} onRecoveryCodes={setCodes} />
                    </>
                )}
                <button type="button" className="button button-secondary" onClick={logout}>
                    {t('nav.logout')}
                </button>
            </div>
        </main>
    )
}
