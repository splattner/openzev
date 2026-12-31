import { act, createElement, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fetchAppSettings, fetchSystemHealth } from '../src/lib/api/auth'
import { queryKeys } from '../src/lib/api/queryKeys'
import { AppSettingsProvider, useAppSettings } from '../src/lib/appSettings'
import { MfaPolicySection } from '../src/features/settings/MfaPolicySection'
import type { AppSettings } from '../src/types/api'
import { waitForCondition } from './helpers/waitForCondition'

const isCurrentSession = vi.hoisted(() => vi.fn(() => true))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ isAuthenticated: true, isCurrentSession }) }))
vi.mock('../src/lib/api/auth', () => ({ fetchAppSettings: vi.fn(), fetchSystemHealth: vi.fn(), updateAppSettings: vi.fn() }))
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))

const POLICY: AppSettings = {
    date_format_short: 'yyyy-MM-dd',
    date_format_long: 'd. MMMM yyyy',
    date_time_format: 'yyyy-MM-dd HH:mm',
    mfa_required: true,
    mfa_grace_period_days: 14,
    updated_at: '2026-01-01T00:00:00Z',
}

const cleanups: (() => void)[] = []
afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup())
    vi.resetAllMocks()
})

async function mountProvider(settings?: AppSettings, withSection = false) {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } })
    if (settings) client.setQueryData(queryKeys.auth.appSettings(), settings)
    const latest = { current: null as ReturnType<typeof useAppSettings> | null }

    function Consumer() {
        const context = useAppSettings()
        useEffect(() => { latest.current = context }, [context])
        return null
    }

    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    await act(async () => root.render(
        createElement(QueryClientProvider, { client },
            createElement(AppSettingsProvider, null, createElement(Consumer), withSection ? createElement(MfaPolicySection) : null)),
    ))
    await waitForCondition(() => latest.current !== null, 'app settings context')
    return { client, container, context: () => latest.current! }
}

describe('AppSettingsProvider', () => {
    it('ignores a late admin save after the account changes', async () => {
        const { client, context } = await mountProvider(POLICY)
        const { applySettings } = context()
        const admin = { ...POLICY, map_tile_url: 'https://tiles.example.org/{z}/{x}/{y}.png' }
        act(() => { expect(applySettings(admin)).toBe(true) })
        const key = queryKeys.auth.appSettings()
        expect(client.getQueryData(key)).toEqual(admin)

        isCurrentSession.mockReturnValueOnce(false)
        const incoming = { date_format_short: POLICY.date_format_short }
        act(() => { client.setQueryData(key, incoming) })
        expect(applySettings(admin)).toBe(false)
        expect(client.getQueryData(key)).toEqual(incoming)
    })

    it('keeps fallback date settings in the loading state while the first request is paused', async () => {
        onlineManager.setOnline(false)
        try {
            const { context } = await mountProvider()
            expect(context().isLoading).toBe(true)
            expect(fetchAppSettings).not.toHaveBeenCalled()
            vi.mocked(fetchAppSettings).mockResolvedValueOnce(POLICY)
            await act(async () => { onlineManager.setOnline(true) })
            await waitForCondition(() => !context().isLoading, 'settings after reconnect')
            expect(context().settings).toEqual(POLICY)
        } finally {
            onlineManager.setOnline(true)
        }
    })

    it('restarts an overlapping read so a stale response cannot hide this save or a newer edit', async () => {
        const { client, context } = await mountProvider(POLICY)
        const key = queryKeys.auth.appSettings()
        const saved: AppSettings = { ...POLICY, date_format_short: 'dd/MM/yyyy', updated_at: '2026-01-01T00:01:00.123100Z' }
        const newer: AppSettings = { ...saved, date_format_long: 'yyyy-MM-dd', updated_at: '2026-01-01T00:01:00.123900Z' }
        const pending = Promise.withResolvers<AppSettings>()
        vi.mocked(fetchAppSettings).mockReturnValueOnce(pending.promise).mockResolvedValueOnce(newer)
        const refresh = client.refetchQueries({ queryKey: key })
        expect(fetchAppSettings).toHaveBeenCalledOnce()
        await act(async () => {
            context().applySettings(saved)
            expect(client.getQueryData(key)).toEqual(saved)
            pending.resolve(POLICY)
            await refresh
        })
        await waitForCondition(() => context().settings.updated_at === newer.updated_at, 'latest server settings')
        expect(fetchAppSettings).toHaveBeenCalledTimes(2)
        expect(client.getQueryData(key)).toEqual(newer)

        vi.mocked(fetchAppSettings).mockRejectedValueOnce(new Error('refresh failed'))
        await act(async () => { await client.refetchQueries({ queryKey: key }) })
        await waitForCondition(() => context().isError, 'failed refresh')
        const state = client.getQueryState(key)
        act(() => { context().applySettings(saved) })
        expect(client.getQueryData(key)).toEqual(newer)
        expect(client.getQueryState(key)).toBe(state)
        expect(fetchAppSettings).toHaveBeenCalledTimes(3)
    })

    it('exposes an authenticated fetch failure and recovers after a successful refetch', async () => {
        vi.mocked(fetchAppSettings).mockRejectedValueOnce(new Error('Settings unavailable'))
        const { client, context } = await mountProvider()
        await waitForCondition(() => context().isError, 'authenticated settings fetch failure')

        expect(fetchAppSettings).toHaveBeenCalledOnce()
        expect(context().isError).toBe(true)
        expect(context().isLoading).toBe(false)
        expect(context().hasSettings).toBe(false)
        expect(context().settings.date_format_short).toBe('dd.MM.yyyy')
        expect(context().settings.mfa_required).toBeUndefined()
        expect(context().settings.mfa_grace_period_days).toBeUndefined()

        vi.mocked(fetchAppSettings).mockResolvedValueOnce(POLICY)
        await act(async () => { await client.refetchQueries({ queryKey: queryKeys.auth.appSettings() }) })
        await waitForCondition(
            () => !context().isError && context().settings.mfa_required === POLICY.mfa_required,
            'settings fetch recovery',
        )

        expect(fetchAppSettings).toHaveBeenCalledTimes(2)
        expect(context().settings).toEqual(POLICY)
        expect(context().hasSettings).toBe(true)
        expect(context().isError).toBe(false)
    })

    it('retains the loaded policy and exposes an error after a failed refresh', async () => {
        const { client, context } = await mountProvider(POLICY)
        expect(context().settings).toEqual(POLICY)
        expect(context().isError).toBe(false)

        vi.mocked(fetchAppSettings).mockRejectedValueOnce(new Error('Refresh unavailable'))
        await act(async () => { await client.refetchQueries({ queryKey: queryKeys.auth.appSettings() }) })
        await waitForCondition(() => context().isError, 'cached settings refresh failure')

        expect(fetchAppSettings).toHaveBeenCalledOnce()
        expect(context().settings).toEqual(POLICY)
        expect(context().isLoading).toBe(false)
        expect(context().hasSettings).toBe(true)
        expect(context().isError).toBe(true)
    })

    it('retries the unavailable policy in place, with busy feedback and recovery after another failure', async () => {
        vi.mocked(fetchSystemHealth).mockResolvedValue({ mfa: { encryption_key_configured: true } } as Awaited<ReturnType<typeof fetchSystemHealth>>)
        vi.mocked(fetchAppSettings).mockRejectedValueOnce(new Error('Settings unavailable'))
        const { container, context } = await mountProvider(undefined, true)
        const retry = () => container.querySelector<HTMLButtonElement>('[role="alert"] button')!
        const checkbox = () => container.querySelector<HTMLInputElement>('input[type="checkbox"]')!
        const graceDays = () => container.querySelector<HTMLInputElement>('input[type="number"]')!
        const save = () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!
        await waitForCondition(() => retry() !== null, 'policy retry notice')
        expect(retry().textContent).toBe('common.retry')
        expect(checkbox().matches(':disabled')).toBe(true)
        expect(save().matches(':disabled')).toBe(true)

        let rejectRetry!: (error: Error) => void
        vi.mocked(fetchAppSettings).mockImplementationOnce(() => new Promise<AppSettings>((_, reject) => { rejectRetry = reject }))
        act(() => retry().click())
        await waitForCondition(() => retry().disabled, 'busy retry button')
        expect(retry().getAttribute('aria-busy')).toBe('true')
        expect(retry().textContent).toBe('common.loading')
        act(() => retry().click())
        expect(fetchAppSettings).toHaveBeenCalledTimes(2)

        await act(async () => { rejectRetry(new Error('Still unavailable')) })
        await waitForCondition(() => !retry().disabled, 'retry available after another failure')
        expect(context().isError).toBe(true)
        expect(retry().textContent).toBe('common.retry')
        expect(retry().hasAttribute('aria-busy')).toBe(false)
        expect(graceDays().matches(':disabled')).toBe(true)

        const policy = { ...POLICY, mfa_required: false, mfa_grace_period_days: 0 }
        vi.mocked(fetchAppSettings).mockResolvedValueOnce(policy)
        await act(async () => retry().click())
        await waitForCondition(() => container.querySelector('[role="alert"]') === null, 'successful retry')
        expect(fetchAppSettings).toHaveBeenCalledTimes(3)
        expect(context().settings).toEqual(policy)
        expect(context().isError).toBe(false)
        expect(checkbox().checked).toBe(false)
        expect(checkbox().matches(':disabled')).toBe(false)
        expect(graceDays().value).toBe('0')
        expect(graceDays().matches(':disabled')).toBe(false)
        expect(save().matches(':disabled')).toBe(false)
    })
})
