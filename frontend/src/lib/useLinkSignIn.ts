import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { requestFailureMessage } from './api/errors'
import type { LinkChallenge, LinkConsumeResult } from './api/public'
import { useAuth } from './auth'
import { useLinkExchange } from './linkVisit'

type SignInState =
    | { step: 'signing-in' }
    | { step: 'mfa-required'; challenge: LinkChallenge }
    | { step: 'retry'; resume: () => void }
    | { step: 'error'; error?: string }

/** A visit consumes at most one link, after startup has finished refreshing cookies. */
export function useLinkSignIn<T extends object>(
    consume: (() => Promise<LinkConsumeResult<T>>) | null,
    onSuccess: (result: T) => void,
) {
    const { t } = useTranslation()
    const { completeLinkSignIn, isLoading } = useAuth()
    const exchange = useLinkExchange()
    const started = useRef(false)
    const [state, setState] = useState<SignInState>({ step: consume ? 'signing-in' : 'error' })

    useEffect(() => {
        if (!consume || started.current || isLoading) return
        started.current = true
        void exchange(async current => {
            const result = await consume()
            if (result.mfaRequired) {
                if (current()) setState({ step: 'mfa-required', challenge: result })
                return
            }
            try {
                const account = await completeLinkSignIn()
                if (!account) {
                    if (current()) setState({ step: 'error', error: t('account.sessions.ended') })
                    return
                }
            } catch {
                if (current()) setState({ step: 'retry', resume: () => onSuccess(result) })
                return
            }
            if (current()) onSuccess(result)
        }).catch(err => setState({ step: 'error', error: requestFailureMessage(err, t) }))
    }, [consume, onSuccess, exchange, completeLinkSignIn, isLoading, t])

    return state
}
