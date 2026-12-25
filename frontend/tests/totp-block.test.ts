import { act, createElement } from 'react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { TotpBlock } from '../src/features/account/TotpBlock'
import { renderWithProviders, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

const state = vi.hoisted(() => ({ pushToast: vi.fn(), beginTotpEnrolment: vi.fn(), confirmTotpEnrolment: vi.fn() }))
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: state.pushToast }) }))
vi.mock('../src/lib/api/auth', () => ({
    beginTotpEnrolment: state.beginTotpEnrolment, confirmTotpEnrolment: state.confirmTotpEnrolment, removeTotp: vi.fn(),
}))

const cleanups: Array<() => void> = []
beforeEach(() => {
    vi.clearAllMocks()
    state.beginTotpEnrolment.mockResolvedValue({ provisioning_uri: 'otpauth://totp/x', secret: 'ABC', qr_svg: '<svg></svg>' })
})
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

it.each([
    ['an unreadable secret', { status: 503, data: { code: 'totp_setup_unavailable', detail: 'x' } }, 'account.mfa.setupUnavailable'],
    ['a wrong code', { status: 400, data: { detail: 'Invalid code.' } }, 'account.mfa.invalidCode'],
    ['a lost connection', undefined, 'apiErrors.requestFailed'],
])('tells %s apart when confirming the setup', async (_case, response, message) => {
    state.confirmTotpEnrolment.mockRejectedValue({ isAxiosError: true, response })
    const { container } = await renderWithProviders(
        createElement(TotpBlock, { device: null, onRecoveryCodes: vi.fn(), onRemove: vi.fn() }), cleanups,
    )
    await act(async () => container.querySelector('button')!.click())
    await waitForCondition(() => !!container.querySelector('form'), 'the setup form')
    act(() => setInputValue(container.querySelector('input')!, '123456'))
    await act(async () => {
        container.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    })
    await waitForCondition(() => state.pushToast.mock.calls.length > 0, 'the error toast')
    expect(state.pushToast.mock.calls).toEqual([[message, 'error']])
    expect(container.querySelector('form')).not.toBeNull()
})
