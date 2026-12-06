import { act, createElement } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { TwoFactorSection } from '../src/features/account/TwoFactorSection'
import { VatSettingsSection } from '../src/features/settings/VatSettingsSection'
import type { VatRate } from '../src/types/api'
import { renderWithProviders } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

// A failed load must say so and offer a retry, never pass for "loading" or "empty".
vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (key: string) => key }),
}))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/appSettings', async (importOriginal) => {
    const actual = await importOriginal<typeof import('../src/lib/appSettings')>()
    const settings = { date_format_short: 'dd.MM.yyyy', date_format_long: 'd. MMMM yyyy', date_time_format: 'dd.MM.yyyy HH:mm' }
    return { ...actual, useAppSettings: () => ({ settings, isLoading: false }) }
})
const authApi = vi.hoisted(() => ({ fetchVatRates: vi.fn(), fetchMfaStatus: vi.fn() }))
vi.mock('../src/lib/api/auth', async (importOriginal) => ({
    ...await importOriginal<typeof import('../src/lib/api/auth')>(),
    ...authApi,
}))

const rate: VatRate = { id: 1, rate: '0.0810', valid_from: '2024-01-01', valid_to: null, created_at: '2024-01-01T00:00:00Z', updated_at: '2024-01-01T00:00:00Z' }

const cleanups: Array<() => void> = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))
beforeEach(() => vi.clearAllMocks())

const alertIn = (container: HTMLElement) => container.querySelector<HTMLElement>('[role="alert"]')
const retry = (alert: HTMLElement) => act(async () => { alert.querySelector('button')!.click() })

describe('VAT settings', () => {
    it('says the rates could not be loaded, without claiming there is no active rate, and retries', async () => {
        authApi.fetchVatRates.mockRejectedValueOnce(new Error('offline')).mockResolvedValue([rate])
        const { container } = await renderWithProviders(createElement(VatSettingsSection), cleanups)
        await waitForCondition(() => alertIn(container) !== null, 'the load error')

        expect(alertIn(container)!.textContent).toContain('adminVatSettings.loadError')
        expect(container.textContent).not.toContain('adminVatSettings.emptyTitle')
        expect(container.textContent).not.toContain('adminVatSettings.stats.none')

        await retry(alertIn(container)!)
        await waitForCondition(() => container.querySelector('tbody tr') !== null, 'the rates after retry')
        expect(alertIn(container)).toBeNull()
    })

    it('shows an empty state when no rate exists', async () => {
        authApi.fetchVatRates.mockResolvedValue([])
        const { container } = await renderWithProviders(createElement(VatSettingsSection), cleanups)
        await waitForCondition(() => container.querySelector('.empty-state') !== null, 'the empty state')
        expect(container.querySelector('.empty-state')!.textContent).toContain('adminVatSettings.emptyTitle')
    })
})

describe('Two-factor section', () => {
    it('shows a skeleton while loading, then says the status could not be loaded instead of loading forever', async () => {
        let fail!: (error: Error) => void
        authApi.fetchMfaStatus.mockReturnValueOnce(new Promise((_, reject) => { fail = reject }))
        const props = { onRemoveTotp: vi.fn(), onRemovePasskey: vi.fn() }
        const { container } = await renderWithProviders(createElement(TwoFactorSection, props), cleanups)

        expect(container.querySelector('.skeleton-block')).not.toBeNull()
        expect(container.textContent).not.toContain('common.loading')

        await act(async () => { fail(new Error('offline')) })
        await waitForCondition(() => alertIn(container) !== null, 'the load error')
        expect(alertIn(container)!.textContent).toContain('account.mfa.loadError')
        expect(container.querySelector('.skeleton-block')).toBeNull()
        expect(alertIn(container)!.querySelector('button')!.textContent).toBe('common.retry')
    })
})
