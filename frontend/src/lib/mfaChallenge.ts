import type { MfaChallenge } from '../types/api'

type Method = MfaChallenge['methods'][number]

/**
 * Offer a choice only when both TOTP and recovery codes are available. Passkey-only accounts
 * cannot generate a six-digit code (two-factor authentication spec §5.1).
 */
export function challengeInput(
    methods: readonly Method[],
    preferRecovery: boolean,
): { recovery: boolean; canToggle: boolean } {
    const totp = methods.includes('totp')
    const recovery = methods.includes('recovery_code')
    return {
        recovery: !totp || (recovery && preferRecovery),
        canToggle: totp && recovery,
    }
}
