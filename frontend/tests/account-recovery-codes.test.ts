import { act, createElement } from 'react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { queryKeys } from '../src/lib/api/queryKeys'
import { AccountProfilePage } from '../src/pages/AccountProfilePage'
import { renderWithDataRouter } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { must_change_password: false }, isImpersonating: false }) }))
vi.mock('../src/lib/appSettings', () => ({ useAppSettings: () => ({ settings: {} }), formatDateTime: (value: string) => value }))
// Only the two-factor card is under test; the page's other cards have their own tests.
vi.mock('../src/features/account/ProfileCard', () => ({ ProfileCard: () => null }))
vi.mock('../src/features/account/PasswordCard', () => ({ PasswordCard: () => null }))
vi.mock('../src/features/account/LinkedAccountsCard', () => ({ LinkedAccountsCard: () => null }))
vi.mock('../src/features/account/SessionsCard', () => ({ SessionsCard: () => null }))
vi.mock('../src/features/account/TokensSection', () => ({ TokensSection: () => null }))
vi.mock('../src/features/account/PasskeysBlock', () => ({ PasskeysBlock: () => null }))
vi.mock('../src/features/account/TotpBlock', () => ({ TotpBlock: () => null }))
const api = vi.hoisted(() => ({ fetchMfaStatus: vi.fn(), regenerateRecoveryCodes: vi.fn() }))
vi.mock('../src/lib/api/auth', async (importOriginal) => ({ ...(await importOriginal<typeof import('../src/lib/api/auth')>()), ...api }))

const cleanups: Array<() => void> = []
beforeEach(() => {
    vi.clearAllMocks()
    window.history.replaceState(null, '', '/')
    api.fetchMfaStatus.mockResolvedValue({
        totp: { confirmed_at: '2026-01-01T00:00:00Z' }, passkeys: [], recovery_codes_remaining: 8, required: false, grace_until: null,
        has_legacy_recovery_codes: true,
    })
    api.regenerateRecoveryCodes.mockResolvedValue({ recovery_codes: ['fresh-code-1', 'fresh-code-2'] })
})
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

it('regenerates the recovery codes only after the page confirms it, keeps the new status when refresh fails', async () => {
    const { container, client } = await renderWithDataRouter(createElement(AccountProfilePage), cleanups)
    const securityTab = Array.from(container.querySelectorAll<HTMLButtonElement>('[role="tab"]'))
        .find((tab) => tab.textContent?.includes('security'))
    if (securityTab) await act(async () => securityTab.click())
    await waitForCondition(() => container.textContent?.includes('account.mfa.regenerateCodes') === true, 'the regenerate button')
    expect(container.textContent).toContain('account.mfa.replaceLegacyCodes')
    const regenerate = () => Array.from(container.querySelectorAll<HTMLButtonElement>('button'))
        .find((button) => button.textContent === 'account.mfa.regenerateCodes')!
    const confirmation = () => container.querySelector<HTMLElement>('.confirm-dialog')

    await act(async () => regenerate().click())
    expect(confirmation()!.textContent).toContain('account.mfa.regenerateConfirmMessage')
    await act(async () => confirmation()!.querySelector<HTMLButtonElement>('.button-secondary')!.click())
    expect(confirmation()).toBeNull()
    expect(api.regenerateRecoveryCodes).not.toHaveBeenCalled()

    await act(async () => regenerate().click())
    api.fetchMfaStatus.mockRejectedValue(new Error('offline'))
    await act(async () => confirmation()!.querySelector<HTMLButtonElement>('.button-danger')!.click())
    await waitForCondition(() => container.textContent?.includes('fresh-code-1') === true, 'the new codes')
    expect(container.textContent).not.toContain('account.mfa.replaceLegacyCodes')
    expect(api.regenerateRecoveryCodes).toHaveBeenCalledOnce()
    await waitForCondition(() => container.textContent?.includes('common.refreshError') === true, 'the refresh warning')
    const dismiss = Array.from(container.querySelectorAll<HTMLButtonElement>('button'))
        .find((button) => button.textContent === 'secretReveal.dismiss')!
    await act(async () => dismiss.click())
    expect(container.textContent).not.toContain('fresh-code-1')
    expect(container.textContent).not.toContain('account.mfa.replaceLegacyCodes')
    const status = client.getQueryData(queryKeys.auth.mfa())
    expect(status).toMatchObject({ recovery_codes_remaining: 2, has_legacy_recovery_codes: false })
    expect(JSON.stringify(status)).not.toContain('fresh-code')
})
