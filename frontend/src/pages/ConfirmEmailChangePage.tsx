import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { focusOnMount } from '../lib/useRouteFocus'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { confirmEmailChange } from '../lib/api/auth'
import { requestFailureMessage } from '../lib/api/errors'
import { Notice } from '../components/Notice'

type Step = 'confirming' | 'done' | 'error'

/**
 * Landing page of the link emailed to a *new* address. Public, because the link
 * is opened from a mailbox and may be opened on another device: the token is the
 * authority. Applying it signs the account out everywhere and starts no
 * session, so success points at the sign-in page.
 */
export function ConfirmEmailChangePage() {
    const { t } = useTranslation()
    const [searchParams] = useSearchParams()
    const [step, setStep] = useState<Step>('confirming')
    const [failure, setFailure] = useState<string>()
    // The link is single-use: React's dev double-effect must not spend it twice.
    const started = useRef(false)

    useEffect(() => {
        if (started.current) return
        started.current = true
        const token = searchParams.get('token') ?? ''
        if (!token) {
            setStep('error')
            return
        }
        confirmEmailChange(token)
            .then(() => setStep('done'))
            .catch((err) => {
                setFailure(requestFailureMessage(err, t))
                setStep('error')
            })
    }, [searchParams, t])

    const errorTitle = failure ? 'account.emailChange.button' : 'auth.emailChange.errorTitle'
    useDocumentTitle(t({
        confirming: 'auth.emailChange.confirming',
        done: 'auth.emailChange.successTitle',
        error: errorTitle,
    }[step]))

    return (
        <main className="center-screen">
            <div className="card verify-card">
                {step === 'confirming' && <p className="muted" role="status">{t('auth.emailChange.confirming')}</p>}
                {step === 'done' && (
                    <>
                        <h1 ref={focusOnMount} tabIndex={-1}>{t('auth.emailChange.successTitle')}</h1>
                        <p className="muted">{t('auth.emailChange.successMessage')}</p>
                    </>
                )}
                {step === 'error' && (
                    <>
                        <h1 ref={focusOnMount} tabIndex={-1}>{t(errorTitle)}</h1>
                        <Notice tone="error">{failure ?? t('auth.emailChange.errorMessage')}</Notice>
                    </>
                )}
                {step !== 'confirming' && (
                    <Link to="/login" className="button button-outline">
                        {t('auth.emailChange.toLogin')}
                    </Link>
                )}
            </div>
        </main>
    )
}
