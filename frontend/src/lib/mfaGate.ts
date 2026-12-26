import { matchPath } from 'react-router-dom'
import type { MfaStatus } from '../types/api'

/**
 * During grace the prompt can be dismissed for the session. After the deadline, or without one,
 * enrolment is mandatory. Always allow /account so users can enrol (two-factor authentication
 * spec §7.3).
 */
export type MfaGateState = 'pass' | 'grace' | 'hard'

export function mfaGateState(
    status: MfaStatus | undefined,
    options: { now: number; dismissed: boolean; impersonating: boolean; pathname: string },
): MfaGateState {
    if (!status || options.impersonating) return 'pass'
    const enrolled = Boolean(status.totp?.confirmed_at) || status.passkeys.length > 0
    if (!status.required || enrolled || matchPath('/account', options.pathname)) return 'pass'

    const inGrace = status.grace_until !== null && new Date(status.grace_until).getTime() > options.now
    if (inGrace) return options.dismissed ? 'pass' : 'grace'
    return 'hard'
}
