import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flush } from './pdf-test-utils'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/appSettings', () => ({ useAppSettings: () => ({ settings: {} }), formatShortDate: (date: string) => date }))
vi.mock('../src/lib/api/auth', () => ({
    fetchOAuthProviders: vi.fn(),
    fetchSocialAccounts: vi.fn(() => Promise.resolve([])),
    deleteSocialAccount: vi.fn(),
    oauthLinkInitiate: vi.fn(),
}))

import { LinkedAccountsCard } from '../src/features/account/LinkedAccountsCard'
import * as authApi from '../src/lib/api/auth'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

async function render(readOnly = false) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    await act(async () => root.render(createElement(MantineProvider, null,
        createElement(QueryClientProvider, { client }, createElement(LinkedAccountsCard, { onUnlink: vi.fn(), readOnly })),
    )))
    await flush()
    return { container, client, unmount: () => { act(() => root.unmount()); container.remove() } }
}

describe('LinkedAccountsCard providers', () => {
    beforeEach(() => vi.clearAllMocks())

    it('reports a failed load with a retry, not an empty list', async () => {
        vi.mocked(authApi.fetchOAuthProviders).mockRejectedValue(new Error('down'))
        const { container, unmount } = await render()
        expect(container.textContent).toContain('account.providersLoadError')
        expect(container.querySelector('[role="alert"] button')).toBeTruthy()
        expect(container.textContent).not.toContain('account.noProviders')
        unmount()
    })

    it('says no provider is configured only after an empty response', async () => {
        vi.mocked(authApi.fetchOAuthProviders).mockResolvedValue([])
        const { container, unmount } = await render()
        expect(container.textContent).toContain('account.noProviders')
        expect(container.textContent).not.toContain('account.providersLoadError')
        unmount()
    })

    it('explains a paused lookup and resumes it after reconnecting', async () => {
        vi.mocked(authApi.fetchOAuthProviders).mockResolvedValue([{ id: 1, name: 'demo', display_name: 'Demo', enabled: true }])
        onlineManager.setOnline(false)
        const { container, unmount } = await render()
        try {
            expect(container.querySelector('[role="status"]')?.textContent).toBe('common.offlineLoad')
            expect(container.textContent).not.toContain('account.linkAccount')
            await act(async () => onlineManager.setOnline(true))
            await vi.waitFor(async () => {
                await flush()
                expect(container.textContent).toContain('account.linkAccount')
            })
            expect(container.textContent).not.toContain('common.offlineLoad')
        } finally {
            onlineManager.setOnline(true)
            unmount()
        }
    })

    it('waits for the linked account lookup and lets the user retry it before offering any action', async () => {
        vi.mocked(authApi.fetchOAuthProviders).mockResolvedValue([{ id: 1, name: 'google', display_name: 'Google', enabled: true }])
        vi.mocked(authApi.fetchSocialAccounts).mockRejectedValueOnce(new Error('down')).mockResolvedValueOnce([
            { id: 2, provider_name: 'google', provider_display_name: 'Google', uid: '42', created_at: '2026-01-01' },
        ])
        const { container, unmount } = await render()
        expect(container.textContent).toContain('account.linkedAccountsLoadError')
        expect(container.textContent).not.toContain('account.linkAccount')
        await act(async () => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
        await flush()
        expect(container.textContent).toContain('account.unlinkAccount')
        unmount()
    })

    it('allows read-only retries and keeps cached providers visible when refreshing fails', async () => {
        vi.mocked(authApi.fetchOAuthProviders).mockResolvedValue([{ id: 1, name: 'google', display_name: 'Google', enabled: true }])
        vi.mocked(authApi.fetchSocialAccounts).mockRejectedValueOnce(new Error('down')).mockResolvedValue([])
        const { container, client, unmount } = await render(true)
        const retry = container.querySelector<HTMLButtonElement>('[role="alert"] button')!
        expect(retry.matches(':disabled')).toBe(false)
        await act(async () => retry.click())
        await flush()
        vi.mocked(authApi.fetchOAuthProviders).mockRejectedValueOnce(new Error('refresh failed'))
        await act(async () => { await client.refetchQueries() })
        await flush()
        expect(container.querySelector('[role="status"]')?.textContent).toContain('common.refreshError')
        expect(container.textContent).toContain('Google')
        expect(container.querySelector('.actions-row-between button:disabled')).toBeTruthy()
        unmount()
    })

    it('lists the configured providers', async () => {
        vi.mocked(authApi.fetchOAuthProviders).mockResolvedValue([{ id: 1, name: 'google', display_name: 'Google', enabled: true }])
        const { container, unmount } = await render()
        expect(container.textContent).toContain('Google')
        expect(container.textContent).not.toContain('account.noProviders')
        unmount()
    })
})
